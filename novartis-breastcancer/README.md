# Novartis - Breast Cancer Progression Prediction

Competition: https://www.kaggle.com/competitions/novartis-breastcancer (closes 2027-03-18, entry deadline 2027-03-11)

## Problem

Survival ranking: for each patient, predict the risk of earlier disease progression after Day 99. A higher prediction means a higher risk of earlier progression. This is a code competition (internet off). It awards points and medals, with $50k over 7 prizes. The submission file is `submission.csv` with columns `USUBJID,prediction`.

## Data

| Item | Value |
|---|---|
| Train | 1,146 patients × 295 columns, all `STUDYTYPE=2` (observational registry) |
| Test (hidden) | about 920 patients: about 574 registry and about 346 interventional trial |
| Targets | `PROGRESS` (event indicator, 52.9% events) and `PROGRESSDAY` (time, more than 99; median 772 days, mean 922) |
| Landmark | All features stop at Day 99 |
| Longitudinal tables | 8 per split: VS (vitals), ECOG, ECG, QS1 and QS2 (quality of life), PriorMED, PriorRAD, PriorSUR. Linked by `USUBJID` |
| Study shift | `THERAPY5` and 59 other columns are all-zero in train but active for trial patients in test |

## Evaluation

Harrell's C-index computed separately for `STUDYTYPE=1` (trial) and `STUDYTYPE=2` (registry), then averaged. It follows the same convention as `lifelines.utils.concordance_index(PROGRESSDAY, -prediction, PROGRESS)`.

## Validation

`StratifiedKFold(5)` on the event indicator. Train has one study type, so the local score is the plain C-index on registry rows, computed with an own implementation (lifelines convention). It cannot measure the trial stratum or the study shift. From v3 the notebook also repeats the CV 3 times (seeds 42, 7, 2026; 5 repeats from v4) and scores a trial-like slice of the registry (see v3). See [workflow](../docs/workflow.md#validation-rules).

## Approach

### v1: longitudinal aggregates + Cox + XGBoost survival ([notebook](v1-cox-xgb-survival.ipynb))
- Per-patient aggregates of each longitudinal table: count of records, last day, and for numeric measures the last, mean, min, max and first-to-last change. Categorical measures become dummy counts.
- Cleanup: drop identifiers and columns that are constant in train (they would be useless and could break on trial patients). Add missingness flags for columns with more than 5% NaN. Feature names are sanitised for XGBoost.
- Model A: penalised linear Cox through XGBoost `gblinear` with `survival:cox`. `lifelines` is not available offline in the Kaggle image.
- Model B: XGBoost trees with `survival:cox` (depth 3, learning rate 0.02, early stopping on `cox-nloglik`).
- Rank-average blend of A and B. The weight is chosen on OOF C-index, then both models are refitted on all patients.
- Outcome: model A gave C-index 0.5000 on every fold (constant predictions), so the `gblinear` + `survival:cox` combination did not train usefully. The chosen blend weight is 0.0 on model A, so the submission is XGBoost alone.

### v2: own penalised Cox + trend features + seeded XGBoost ([notebook](v2-cox-trends-seeds.ipynb))
- Penalised Cox proportional-hazards model implemented directly: Breslow partial likelihood with an L2 penalty, minimised with L-BFGS on standardised features; penalty chosen on OOF among 1, 5 and 20.
- Trend features inside the Day-99 window: least-squares slope of each numeric measure against day, number of distinct assessment days, days since the last assessment.
- XGBoost `survival:cox` averaged over 3 seeds; depth 2 vs 3 chosen on OOF.
- Outcome: Cox OOF 0.5929 (L2=20), XGBoost depth 2 OOF 0.6292 (depth 3: 0.6260), blend with Cox weight 0.2 OOF 0.6322. Public LB 0.68, below v1. The local split (registry only) does not track the trial stratum of the hidden test, so a better OOF did not carry over.

### v3: compact clinical Cox + trial-like validation + within-study ranks ([notebook](v3-compact-clinical-cox.ipynb))
- Motivation: v2 improved the registry-only OOF (0.6209 to 0.6322) but dropped on the public board (0.69 to 0.68). A research pass over public repos and notebooks (titles only for the 0.71 notebooks, plus one ablation repo) pointed the same way: compact clinical Cox models beat longitudinal aggregates on the public board, visit-summary features hurt CV folds, and the metric is a C-index per `STUDYTYPE`, so only within-study ranks matter. Hypothesis: visit counts, trends, "days since last" and missingness counts describe the care setting and do not transfer to the trial stratum.
- Features: the baseline columns minus the high-level-group indicators (`SAEHLG`, `CTCHLG`, `MHHLG`). From the longitudinal tables only patient attributes are kept: first, max and last ECOG; first and last EORTC scores (`SCORE1`-`SCORE5`); last weight, height, BMI; first systolic BP and heart rate; prior-medication counts, settings, drug classes, response and reason; prior radiotherapy counts and settings; prior surgery counts and residual disease. Plus years since diagnosis from `STAGEINITDAY`. No visit counts, trends, "days since last" or missingness counts.
- Two variants: A (145 features, includes `THERAPY*`/`CMATC*`/`CMCOUNT` and the `has_<table>` flags) and B (123 features, without those). 62 constant columns are dropped.
- Validation: `StratifiedKFold(5)` on the event indicator, 3 repeats (seeds 42, 7, 2026). A second view, the "trial-like slice" of the registry: first ECOG 0-1 and `THERAPY2 == 1` (the dominant regimen, 76% of train), follow-up censored at 1,155 days (38 months). It has 809 patients and an event rate of 0.429 after censoring. Fold SD is about 0.022-0.025.
- Models: own penalised Breslow Cox (L-BFGS, L2 in {5, 20}) and XGBoost `survival:cox` (depth 2, learning rate 0.02, `min_child_weight` 10, subsample 0.8, colsample 0.5, lambda 5, 3 seeds, early stopping 150). Rank-average with the weight chosen on OOF. The final prediction is ranked within each `STUDYTYPE` of the test set.
- CV results (full registry OOF / trial-like slice):

| Variant | L2 | Cox | XGBoost | Blend (cox weight) |
|---|---|---|---|---|
| A | 5 | 0.6008 / 0.5973 | 0.6311 / 0.6297 | 0.6321 / 0.6310 |
| A | 20 | 0.6046 / 0.5996 | 0.6311 / 0.6297 | 0.6324 / 0.6311 |
| B | 5 | 0.6035 / 0.6035 | 0.6306 / 0.6330 | 0.6318 / 0.6342 (0.1, chosen) |
| B | 20 | 0.6074 / 0.6054 | 0.6306 / 0.6330 | 0.6320 / 0.6340 |

- Choice: variant B, L2=5, Cox weight 0.1, chosen by the slice first and the full OOF second. XGBoost ran 226 rounds (x1.1 for the full fit).
- Outcome: public LB 0.70 (v1 0.69, v2 0.68). Submitted on 2026-12-18 from the private kernel `novartis-pfs-v3-compact-clinical-cox-study-ranks`, pushed with the Kaggle CLI (`kaggle kernels push`) instead of the browser import. Run time is about 2 minutes on Kaggle CPU.
- The notebook also prints standardised feature differences between the trial test patients and the training registry. The public test has only 6 synthetic rows, so it printed nothing. At scoring time the log is not visible, so this diagnostic is of limited use.

### v4: three-model within-study rank ensemble ([notebook](v4-three-model-study-ranks.ipynb))
- Keeps the v3 recipe (compact clinical features, trial-like slice validation, within-study ranks) and adds three things: variant C, a CatBoost Cox model and five CV repeats.
- Variant C = variant B minus the adverse-event burden columns (`SAECOUNT`, `CTCCOUNT`, `SAESOC_*`, `CTCSOC_*`, `AEACNRIB`), 86 features. Idea: these columns may describe reporting intensity (care setting) rather than the patient.
- Third model: CatBoost with loss Cox (depth 3, learning rate 0.03, l2 5, 3 seeds, early stopping 150). Rounds: XGBoost 194 (B) / 200 (C), CatBoost 310 (B) / 290 (C).
- Validation: same frame as v3 with 5 CV repeats (seeds 42, 7, 2026, 11, 101). Fold SD is about 0.027.
- Blend: weights over Cox, XGBoost and CatBoost chosen on the simplex grid (step 0.1) by the sum of the full and slice C-index. The final prediction is ranked within each `STUDYTYPE`.
- CV results (full registry OOF / trial-like slice):

| Variant | L2 | Cox | XGBoost | CatBoost | Blend (cox / xgb / cb weights) |
|---|---|---|---|---|---|
| B | 5 | 0.6037 / 0.6040 | 0.6299 / 0.6322 | 0.6235 / 0.6112 | 0.6319 / 0.6332 (0.2 / 0.7 / 0.1, chosen) |
| B | 20 | 0.6069 / 0.6054 | 0.6299 / 0.6322 | 0.6235 / 0.6112 | 0.6327 / 0.6324 (0.2 / 0.6 / 0.2) |
| C | 5 | 0.6152 / 0.6103 | 0.6292 / 0.6301 | 0.6225 / 0.6112 | 0.6328 / 0.6313 (0.2 / 0.7 / 0.1) |
| C | 20 | 0.6168 / 0.6100 | 0.6292 / 0.6301 | 0.6225 / 0.6112 | 0.6327 / 0.6309 |

- Outcome: equal to v3 (0.6318 / 0.6342) within noise. CatBoost is weaker than XGBoost and gets only 10% weight. Dropping the adverse-event burden does not help the slice.
- Not submitted: a submission would only measure noise at two decimals. v3 stays the selected submission.

## Results

| Version | What changed | Local metric (OOF C-index, registry) | Public LB | Date |
|---|---|---|---|---|
| v1 | Longitudinal aggregates; linear Cox (gblinear): 0.5000 on all folds; XGBoost `survival:cox` OOF 0.6209 (folds 0.6148, 0.5848, 0.6545, 0.6220, 0.6385); blend weight 0.0 on Cox | 0.6209 | 0.69 | 2026-12-18 |
| v2 | Own penalised Cox (0.5929) + trend features + 3-seed XGBoost depth 2 (0.6292); blend Cox 0.2 | 0.6322 | 0.68 | 2026-12-18 |
| v3 (selected) | Compact clinical features (variant B, 123), own Cox L2=5 + 3-seed XGBoost depth 2; blend Cox 0.1; ranks within each `STUDYTYPE`. Trial-like slice 0.6342 | 0.6318 | 0.70 | 2026-12-18 |
| v4 | Variant C (86 features, no adverse-event burden) added; CatBoost Cox as third model; 5 CV repeats; 3-model blend 0.2 / 0.7 / 0.1 on variant B l2=5. Trial-like slice 0.6332 | 0.6319 | not submitted | 2026-12-18 |

The leaderboard shows two decimals. Context on 2026-12-18: top public score 0.71, most teams between 0.69 and 0.71, v1 at position about 290. v3 (0.70) is the selected submission; v4 was not submitted.

## Notes

- `lifelines` is not available offline, so the C-index and the Cox model are implemented without it.
- XGBoost rejects feature names that contain `[`, `]` or `<`.
- The public score (0.69) is above the local OOF C-index (0.6209). A likely reason is that the trial stratum is easier to rank, but this is not verified: the local split has no trial patients.
- Fold scores range from 0.5848 to 0.6545, so with 1,146 patients the local metric is noisy.

- v2 improved the local OOF by 0.011 and lost 0.01 on the public leaderboard. With registry-only training data, the local metric is not a reliable guide for the trial stratum.
- v3 used fewer, clinical features and transferred better than the roughly 400 aggregates of v2. Local OOF was flat (0.6318 vs 0.6322) while the public score rose 0.02 over v2, so OOF differences below 0.01 do not decide anything.
- The trial-like slice ranked variant B above A, which matches the public result. v3 is the selected submission.

## Next ideas

- A validation scheme that imitates the study shift (for example, weight or hold out patients whose trial-specific columns are active) before trusting any OOF gain.
- Drop the Cox component from the blend, or keep it only if it helps on such a shift-aware split.
- Monotone constraints and fewer, more robust features in the XGBoost model.
- TabPFN v2 from offline wheels, as a model with a different inductive bias.
- Target encoding of the `MHSOC` / `CMATC` code groups.
- More CV repeats are not the lever: v4 went from 3 to 5 repeats and the differences stayed inside the noise.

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

### v5: members with a different inductive bias ([notebook](v5-different-biases.ipynb))
- Motivation: v4 added CatBoost Cox, which is the same bias as XGBoost Cox (boosted trees on a partial likelihood), and gained nothing. v5 keeps the v3 features (variant B, 123), folds (5-fold x 3 repeats, seeds 42, 7, 2026) and trial-like slice, and tests members that model the problem in a different way.
- TabPFN v2 offline: the official Prior Labs wheel dataset `prior-labsai/tabpfn-2-2-1-whl` (tabpfn 2.2.1, Apache 2.0) installed with `pip --no-index --no-deps`, and the official Kaggle Model `prior-labsai/tabpfn-v2-models/other/default/1` (v2 classifier and regressor checkpoints, Prior Labs License = Apache 2.0 with attribution; 2.5 and later weights are non-commercial, so they are not used). Two fixes were necessary: the image has `huggingface-hub` 1.x (tabpfn 2.2.1 pins `<1`, hence `--no-deps`) and lacks `posthog` (telemetry import of `tabpfn-common-utils`, replaced by an offline no-op stub). The notebook "Breasts and Hope" (prvsiyan) also uses TabPFN v2; its code was not read or copied (Kaggle pages need JS), only its input list. GPU T4, total run time 387 s.
- Members (all on the same 15 folds):
  - `aft`: XGBoost `survival:aft`, log-normal, depth 2, 3 seeds.
  - `et_pv`: ExtraTrees regressor (500 trees, leaf 20) on RMST pseudo-values (Kaplan-Meier jackknife at 1,155 days, computed inside the training fold). `scikit-survival` is not in the image, so this replaces a random survival forest.
  - `pfn_pv`: TabPFN v2 regressor on the same pseudo-values. `pfn_clf`: TabPFN v2 classifier on "progressed by day H", H in {365, 730}, censored-before-H patients left out of that horizon, ranks averaged.
  - `cox_te`, `xgb_te`: v3 members plus 3 features from a survival encoding of the 96 medical-history codes (`MHHLG`, `MHSOC`): per code log((observed + 5) / (Nelson-Aalen expected + 5)), out-of-fold (inner 5-fold for training rows), summarised per patient as sum, max and min.
- Members alone (repeat-averaged OOF full / slice; Spearman with the XGBoost member):

| Member | Full | Slice | Fold mean (SD) | rho vs xgb |
|---|---|---|---|---|
| cox | 0.6052 | 0.6048 | 0.6009 (0.023) | 0.670 |
| xgb | 0.6300 | 0.6317 | 0.6268 (0.024) | 1.000 |
| aft | 0.6298 | 0.6286 | 0.6273 (0.023) | 0.969 |
| et_pv | 0.6304 | 0.6278 | 0.6315 (0.025) | 0.891 |
| cox_te | 0.6059 | 0.6045 | 0.6006 (0.025) | 0.665 |
| xgb_te | 0.6270 | 0.6267 | 0.6239 (0.022) | 0.986 |
| pfn_pv | 0.6273 | 0.6247 | 0.6345 (0.024) | 0.872 |
| pfn_clf | 0.6334 | 0.6330 | 0.6308 (0.022) | 0.890 |

- Blends against the base (the v3 blend 0.1 Cox + 0.9 XGBoost, here 0.6313 / 0.6331), 15 paired folds:

| Candidate | Full | Slice | Paired full gain (SE) | Fold wins full / slice |
|---|---|---|---|---|
| base + aft 0.35 | 0.6318 | 0.6328 | +0.0007 (0.0008) | 8 / 7 |
| base + xgb_te 0.2 | 0.6306 | 0.6319 | -0.0007 (0.0004) | 6 / 3 |
| base + et_pv 0.35 | 0.6340 | 0.6352 | +0.0044 (0.0014) | 12 / 9 |
| base + pfn_pv 0.2 | 0.6326 | 0.6338 | +0.0033 (0.0006) | 13 / 15 |
| base + pfn_both 0.35 (pv 0.5, clf 0.5) | 0.6347 | 0.6359 | +0.0053 (0.0011) | 13 / 14 |
| equal 1/6: cox, xgb, aft, et_pv, pfn_pv, pfn_clf | 0.6359 | 0.6355 | +0.0074 (0.0015) | 14 / 12 |
| base + pfn_clf 0.5 (chosen by the rule) | 0.6360 | 0.6370 | +0.0047 (0.0019) | 11 / 11 |

- Decision rule, fixed in the notebook before the run: beat the base on both views, at least 10/15 paired full wins and 9/15 slice wins, mean paired full gain above 2 SE; among those, highest full + slice. Chosen: base + `pfn_clf` at 0.5, weights cox 0.05 / xgb 0.45 / pfn_clf 0.5, OOF 0.6360, slice 0.6370 (v3 in this run 0.6313 / 0.6331; v3 as reported 0.6318 / 0.6342). The final prediction is ranked within each `STUDYTYPE`.
- What failed: the AFT member is almost the same ranking as XGBoost Cox (rho 0.969) and adds nothing; the medical-history survival encoding makes both members worse (XGBoost 0.6300 to 0.6270; swap blend -0.0028 / -0.0050), so the code groups carry no transferable signal beyond the existing `MHSOC` columns. What helps: the TabPFN members and, less, ExtraTrees on pseudo-values (rho 0.87-0.89 with XGBoost). All gains are below the 0.01 threshold on the pooled views, but the TabPFN blends win 13-15 of 15 paired folds, which is the "consistent paired wins" condition. The choice among 24 candidates on the same OOF adds some optimism (about 0.001-0.002).
- Kernel: [`ajuarez93/novartis-pfs-v5-different-biases-tabpfn-aft-te`](https://www.kaggle.com/code/ajuarez93/novartis-pfs-v5-different-biases-tabpfn-aft-te) (public, internet off, GPU). Submitted on 2026-12-19: public LB 0.69 (v3 stays at 0.70). The expected gain (+0.005 C-index) is below the two-decimal resolution of the board.

### v6: compact clinical panel and three different rankers ([notebook](v6-compact-three-rankers.ipynb))
- Motivation: v5 added TabPFN to the 123-column v3 panel and gained a little. v6 asks a different question: are the 123 columns themselves the problem? Public notebooks that score about 0.71 share two traits that v1 to v5 did not use: a small clinical feature list, and rankers of different types (progression-by-horizon classifiers, trees on martingale residuals, pairwise ranking). All code is new; only these ideas were taken.
- Same 15 folds (5-fold x 3 repeats, seeds 42, 7, 2026) and trial-like slice as v3. Two changes in the protocol: (1) XGBoost uses a fixed 226 rounds, not early stopping on the validation fold. The v3 recipe re-run this way scores 0.6273 / 0.6292 instead of the reported 0.6318 / 0.6342, so part of the old numbers was optimism. (2) Blends average ranks computed inside each validation fold. A step is kept if the mean paired full gain is above 1 SE, at least 10 of 15 folds are won, and the slice does not lose.
- Compact panel `K0`, 29 columns: age group, menopause, stage, years since diagnosis, metastatic sites, receptors, grade, dose action, prior-therapy counts, prior radiotherapy and surgery counts, ECOG first/max/last.
- Ablations (pooled OOF full / slice; paired gain vs previous kept step, SE, folds won full / slice):

| Step | OOF full / slice | Paired gain (SE) | Folds won |
|---|---|---|---|
| S0 v3 recipe, 123 columns, fixed rounds | 0.6273 / 0.6292 | | |
| S1 same recipe on `K0` | 0.6415 / 0.6393 | +0.0139 (0.0023) | 14 / 11 |
| S2 + horizon classifiers (IPCW) | 0.6448 / 0.6440 | +0.0038 (0.0017) | 11 / 11 |
| S3 + extra trees on martingale residuals (kept, final) | 0.6460 / 0.6462 | +0.0021 (0.0014) | 10 / 11 |
| S4 + pairwise linear ranker, logistic loss (not kept) | 0.6461 / 0.6447 | +0.0007 (0.0010) | 8 / 8 |
| S4b same with squared-hinge loss (not kept) | 0.6465 / 0.6454 | +0.0007 (0.0010) | 9 / 8 |

- S3 against S0, paired over 15 folds: +0.0198 full (15 of 15 folds won) and +0.0193 slice (13 of 15). On three new seeds (11, 101, 555) the gain is +0.0257 full (15 of 15) and +0.0240 slice (15 of 15). The new seeds change fold assignment only, not the patients, so they do not remove selection effects.
- Feature groups (change in OOF C, mean of XGBoost and the horizon ranker, added to `K0`): quality-of-life scores -0.011, body measures -0.011, medical-history codes -0.004, others within 0.001. Removing metastatic sites costs -0.023; every other group in `K0` costs 0.001 to 0.008. The sparse code blocks, vitals/ECG/QoL means and prior-therapy recency features (tested on both panels) do not help: recency gives +0.003 on the 123 columns and nothing on `K0`.
- Pairwise ranker: right risk direction, stable over repeats (SD 0.0015), 0.636 alone on the registry and 0.630 on the slice, but its marginal contribution is at most +0.001. Not kept.
- Final model: registry head = equal rank average of XGBoost Cox, horizon classifiers and martingale trees on `K0`; the martingale trees use a wider 81-column panel (the 123 columns minus the sparse adverse-event and history blocks, plus the 16 recency columns, `max_features` 0.2). Trial head = 0.75 registry head + 0.25 the v3 recipe, a hedge because public reports say compact-only models transferred worse to the trial than their registry score suggested. The hedge is a judgement, not a measured gain; it costs 0.003 on the registry (0.6433 / 0.6439). All members are ranked inside each `STUDYTYPE` before blending.
- What cannot be measured: the trial stratum. Train has registry patients only, so "separate models per study" cannot be trained, only separate blend heads. The panel was designed and checked on the same 1,146 patients, so some of the gain is selection.
- Compared with v5 (0.6360 / 0.6370 with early-stopped base): v6 is +0.010 on OOF, with the caveat that v5's base had the early-stopping optimism and v6 does not.
- Kernel: [`ajuarez93/novartis-pfs-v6-compact-three-rankers`](https://www.kaggle.com/code/ajuarez93/novartis-pfs-v6-compact-three-rankers), version 2 (public, internet off, CPU only, run time about 250 s, `submission.csv` written). The tables above are from the local run; the Kaggle run (other library versions) differs by 0.0005 or less: registry head 0.6462 / 0.6467, trial head 0.6434 / 0.6446, new-seed gain +0.0255 (15 of 15 folds). Not submitted; to be reviewed.

## Public notebooks on Kaggle

The notebooks in this folder are the same files pushed to Kaggle. v2 to v6 are public kernels (internet off, as the
competition requires); v1 stays in this repository only.

| Version | Kernel |
|---|---|
| v2 | https://www.kaggle.com/code/ajuarez93/novartis-pfs-v2-penalised-cox-trends-seeded-xg |
| v3 (selected) | https://www.kaggle.com/code/ajuarez93/novartis-pfs-v3-compact-clinical-cox-study-ranks |
| v4 | https://www.kaggle.com/code/ajuarez93/novartis-pfs-v4-three-model-study-ranks |
| v5 | https://www.kaggle.com/code/ajuarez93/novartis-pfs-v5-different-biases-tabpfn-aft-te |
| v6 | https://www.kaggle.com/code/ajuarez93/novartis-pfs-v6-compact-three-rankers |

## Results

| Version | What changed | Local metric (OOF C-index, registry) | Public LB | Date |
|---|---|---|---|---|
| v1 | Longitudinal aggregates; linear Cox (gblinear): 0.5000 on all folds; XGBoost `survival:cox` OOF 0.6209 (folds 0.6148, 0.5848, 0.6545, 0.6220, 0.6385); blend weight 0.0 on Cox | 0.6209 | 0.69 | 2026-12-18 |
| v2 | Own penalised Cox (0.5929) + trend features + 3-seed XGBoost depth 2 (0.6292); blend Cox 0.2 | 0.6322 | 0.68 | 2026-12-18 |
| v3 (selected) | Compact clinical features (variant B, 123), own Cox L2=5 + 3-seed XGBoost depth 2; blend Cox 0.1; ranks within each `STUDYTYPE`. Trial-like slice 0.6342 | 0.6318 | 0.70 | 2026-12-18 |
| v4 | Variant C (86 features, no adverse-event burden) added; CatBoost Cox as third model; 5 CV repeats; 3-model blend 0.2 / 0.7 / 0.1 on variant B l2=5. Trial-like slice 0.6332 | 0.6319 | not submitted | 2026-12-18 |
| v5 | TabPFN v2 offline (classifier on progression by day 365/730) as a member with a different bias, 0.05 Cox / 0.45 XGBoost / 0.5 TabPFN; 11/15 paired fold wins on both views. AFT and medical-history survival encoding tried and failed. Trial-like slice 0.6370 | 0.6360 | 0.69 | 2026-12-19 |
| v6 | Compact 29-column panel; XGBoost Cox + horizon classifiers + martingale extra trees, ranks inside each `STUDYTYPE`; trial head hedged 25% with v3. Fixed-round protocol (v3 re-run: 0.6273). Trial-like slice 0.6462 | 0.6460 | 0.69 | 2026-12-21 |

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
- TabPFN v2 from offline wheels: done in v5 (helps). Next: more TabPFN estimators or horizons, and the equal-weight 6-member blend, which has the largest paired fold gain (+0.0074).
- Target encoding of the medical-history codes: done in v5 (hurts). `CMATC` was not encoded: 56 of its 69 columns are constant in train.
- More CV repeats are not the lever: v4 went from 3 to 5 repeats and the differences stayed inside the noise.

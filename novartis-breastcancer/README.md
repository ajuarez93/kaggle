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

`StratifiedKFold(5)` on the event indicator. Train has one study type, so the local score is the plain C-index on registry rows, computed with an own implementation (lifelines convention). It cannot measure the trial stratum or the study shift. See [workflow](../docs/workflow.md#validation-rules).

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

## Results

| Version | What changed | Local metric (OOF C-index, registry) | Public LB | Date |
|---|---|---|---|---|
| v1 | Longitudinal aggregates; linear Cox (gblinear): 0.5000 on all folds; XGBoost `survival:cox` OOF 0.6209 (folds 0.6148, 0.5848, 0.6545, 0.6220, 0.6385); blend weight 0.0 on Cox | 0.6209 | 0.69 | 2026-12-18 |
| v2 | Own penalised Cox (0.5929) + trend features + 3-seed XGBoost depth 2 (0.6292); blend Cox 0.2 | 0.6322 | 0.68 | 2026-12-18 |

The leaderboard shows two decimals. Context on 2026-12-18: top public score 0.71, most teams between 0.69 and 0.71, v1 at position about 290.

## Notes

- `lifelines` is not available offline, so the C-index and the Cox model are implemented without it.
- XGBoost rejects feature names that contain `[`, `]` or `<`.
- The public score (0.69) is above the local OOF C-index (0.6209). A likely reason is that the trial stratum is easier to rank, but this is not verified: the local split has no trial patients.
- Fold scores range from 0.5848 to 0.6545, so with 1,146 patients the local metric is noisy.

- v2 improved the local OOF by 0.011 and lost 0.01 on the public leaderboard. With registry-only training data, the local metric is not a reliable guide for the trial stratum; v1 stays the selected submission.

## Next ideas

- A validation scheme that imitates the study shift (for example, weight or hold out patients whose trial-specific columns are active) before trusting any OOF gain.
- Drop the Cox component from the blend, or keep it only if it helps on such a shift-aware split.
- Monotone constraints and fewer, more robust features in the XGBoost model.

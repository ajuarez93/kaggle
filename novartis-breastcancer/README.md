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

## Results

| Version | What changed | Local metric (OOF C-index, registry) | Public LB | Date |
|---|---|---|---|---|
| v1 | Longitudinal aggregates; linear Cox (gblinear): 0.5000 on all folds; XGBoost `survival:cox` OOF 0.6209 (folds 0.6148, 0.5848, 0.6545, 0.6220, 0.6385); blend weight 0.0 on Cox | 0.6209 | 0.69 | 2026-12-18 |

The leaderboard shows two decimals. Context on 2026-12-18: top public score 0.71, most teams between 0.69 and 0.71, v1 at position about 290.

## Notes

- `lifelines` is not available offline, so the C-index and the Cox model are implemented without it.
- XGBoost rejects feature names that contain `[`, `]` or `<`.
- The public score (0.69) is above the local OOF C-index (0.6209). A likely reason is that the trial stratum is easier to rank, but this is not verified: the local split has no trial patients.
- Fold scores range from 0.5848 to 0.6545, so with 1,146 patients the local metric is noisy.

## Next ideas

- A real penalised Cox model: ship `lifelines` as an attached dataset, or implement CoxNet.
- Per-patient trend features, such as slopes within the Day-99 window.
- Monotone constraints in the XGBoost model.
- More seeds per model.

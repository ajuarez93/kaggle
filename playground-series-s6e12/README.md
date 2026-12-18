# Playground Series S6E12: Predicting Employee Attrition

Competition: https://www.kaggle.com/competitions/playground-series-s6e12 (closes 2026-12-31)

## Problem

Predict whether an employee leaves the company. The target is `attrition` (Yes/No). Submission: one probability per test row.

## Data

| Item | Value |
|---|---|
| Train | 699,689 rows × 29 columns |
| Test | 299,867 rows |
| Target | `attrition`, 17.8% positive |
| Categorical columns | 6: gender, marital_status, education_level, department, job_role (25 levels), work_mode |
| Boolean columns | 1 |
| Missing values | none |

## Evaluation

ROC AUC on the predicted probability. Local metric: out-of-fold (OOF) AUC with `StratifiedKFold(5, shuffle=True, random_state=42)`.

## Approach

### v1: LightGBM baseline ([notebook](v1-lgbm-baseline.ipynb))
- Raw features only. String columns become pandas `category`; test categories are aligned to train.
- LightGBM, learning rate 0.05, `num_leaves=63`, early stopping (100 rounds) on fold AUC.
- Test prediction is the mean over the 5 fold models.

### v2: LightGBM + CatBoost rank blend ([notebook](v2-lgb-catboost-blend.ipynb))
- 8 added features: ratio and difference features such as income per year of tenure, tenure share of career, income per job level.
- LightGBM with learning rate 0.02 and stronger regularisation.
- CatBoost with native categorical handling (`cat_features`), depth 7, learning rate 0.06.
- Rank-average blend of both. The weight is chosen on OOF AUC (grid 0.0 to 1.0, step 0.1).

## Results

| Version | What changed | Local metric (OOF AUC) | Public LB | Date |
|---|---|---|---|---|
| v1 | LightGBM baseline, raw features | 0.83511 | 0.83669 | 2026-12-17 |
| v2 | 8 ratio features, LightGBM (lr 0.02) + CatBoost, rank blend | pending | pending | pending |

Context on 2026-12-17: v1 was at position about 1676 of 2075; the top public score was 0.84164.

## Notes

- Public LB is slightly higher than OOF AUC for v1 (0.83669 vs 0.83511). The two are close, so the local split is a reliable guide.
- The gap to the top score is about 0.005 AUC, so gains will probably come from features and model diversity, not from tuning one model.

## Next ideas

- Check whether each v2 feature helps, using OOF AUC with and without it.
- More seeds per model, and a third model family for the blend.
- Target or frequency encoding of `job_role` for LightGBM.
- Hyperparameter search on the strongest single model.

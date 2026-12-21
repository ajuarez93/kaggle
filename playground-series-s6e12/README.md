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

### v2: LightGBM + CatBoost rank blend, not completed ([notebook](v2-lgb-catboost-blend.ipynb))
- 8 added features: ratio and difference features such as income per year of tenure, tenure share of career, income per job level.
- LightGBM with learning rate 0.02 and stronger regularisation.
- CatBoost with native categorical handling (`cat_features`), depth 7, learning rate 0.06.
- Rank-average blend of both. The weight is chosen on OOF AUC (grid 0.0 to 1.0, step 0.1).
- Outcome: LightGBM OOF AUC 0.83425, worse than v1. CatBoost fold 0 reached 0.83576 but took about 40 minutes per fold, so the run was cancelled before the blend.
- Lesson: on this synthetic, nearly additive dataset, ratio features and deeper regularised trees do not help.

### v3: target encoding + GLM-start boosting ([notebook](v3-te-glm-start-boosting.ipynb))
- Features: exact-value frequency for every column; integer part and first decimal for the 11 decimal columns; hundreds digit and last two digits of `monthly_income`.
- Nested out-of-fold target encoding (smoothing m=20) of 29 low-cardinality columns and 3 pairs: `job_role` x `department`, `job_role` x `job_level`, `work_mode` x `department`. Validation rows are encoded from training rows only; training rows use an inner 5-fold.
- Stage A: logistic regression on logit(TE). OOF AUC 0.83323.
- Stage B: LightGBM (6 leaves, learning rate 0.03) started from the Stage A logit through `init_score`: OOF AUC 0.83604. XGBoost depth 3: OOF AUC 0.83616.
- Blend in logit space, weights chosen on OOF: logistic regression 0, LightGBM 0.4, XGBoost 0.6. OOF AUC 0.83628.
- Recipe credit: community write-ups for this competition (GLM-start boosting, small trees, synthetic-data digit and frequency features).

### v4: small trees, per-value GAM, nested logistic stack ([notebook](v4-small-trees-gam-nested-stack.ipynb))
- Same features, folds and nested target encoding as v3. Tree members use fewer leaves and several seeds: LightGBM 4 leaves from the logistic start (3 seeds), XGBoost depth 2 (3 seeds). Single models: 0.83609 and 0.83620 (v3: 0.83604 and 0.83613).
- New member: per-value GAM (one logit weight per column value, plus integer/decimal/income digit columns; L2 logistic regression on a sparse one-hot matrix, L-BFGS). OOF AUC 0.83513. It is also the out-of-fold starting margin of a second 4-leaf LightGBM (0.83569, worse alone than the logistic start).
- Stack: logistic regression (C=0.01) on standardised member logits, scored with a nested second 5-fold split. Nested OOF AUC 0.83637 against 0.83626 for the v3 recipe scored the same way (+0.00011, positive in 5 of 5 stacker folds, fold sd 0.00002).
- Honest reading: the gain is consistent but about 1e-4. Fewer leaves alone gave about +1e-5. Early stopping uses the validation fold in v1 to v4 alike (small optimistic bias, same for all versions).
- Ideas taken from public notebooks of this competition (per-value target encoding, GAM-start boosting, small leaf counts, nested stack); all code written here. No other participant's predictions or files are used.

## Results

| Version | What changed | Local metric (OOF AUC) | Public LB | Date |
|---|---|---|---|---|
| v1 | LightGBM baseline, raw features | 0.83511 | 0.83669 | 2026-12-17 |
| v2 | 8 ratio features, LightGBM (lr 0.02): 0.83425. CatBoost fold 0 only (0.83576). Cancelled | 0.83425 (LightGBM only) | not submitted | 2026-12-17 |
| v3 | Frequency/digit features, nested TE, logistic regression start, LightGBM + XGBoost logit blend | 0.83628 | 0.83791 | 2026-12-17 |
| v4 | 4-leaf LightGBM + depth-2 XGBoost (3 seeds), per-value GAM, GAM-start LightGBM, nested logistic stack | 0.83637 (nested stack; v3 recipe scored the same way: 0.83626) | pending | 2026-12-21 |

Context on 2026-12-17: v1 was at position about 1676 of 2075; the top public score was 0.84164. v3 improved the public score from 0.83669 to 0.83791.

## Notes

- Public LB is slightly higher than OOF AUC for v1 (0.83669 vs 0.83511). The two are close, so the local split is a reliable guide.
- The CV-to-LB gap stayed consistent: public LB minus OOF AUC is +0.0016 for v3 (0.83791 vs 0.83628) and +0.0016 for v1 (0.83669 vs 0.83511). Local OOF AUC therefore tracks the leaderboard.
- The gap to the top score is about 0.005 AUC. v2 showed that ratio features and heavier models do not close it; v3 moves OOF AUC from 0.83511 to 0.83628 with frequency/digit features, target encoding and small trees.

## Next ideas

- More seeds per model for the v3 blend.
- Ablate the feature groups of v3 (frequency, digits, pair encodings) with OOF AUC.
- Tune tree size and learning rate of the Stage B models.

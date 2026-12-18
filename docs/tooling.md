# Tooling

What each tool is used for in this repo, and the settings that matter.

## Python, pandas, numpy
Data loading, feature engineering and arrays. Booleans are cast to int before modelling. The target is mapped to 0/1 (`yes`, `1`, `true` become 1).

## scikit-learn
- `StratifiedKFold` and `GroupKFold` for validation (see [workflow](workflow.md#validation-rules)).
- `roc_auc_score` and `balanced_accuracy_score` for local metrics.
- `TfidfVectorizer` and `LogisticRegression` for the text baseline.

## LightGBM
Gradient boosting for the tabular competition.
- **Categorical handling:** string columns are converted to pandas `category`. LightGBM then handles them natively, with no one-hot encoding. The test columns are built with `pd.Categorical(test[c], categories=train[c].cat.categories)`, so train and test share the same category codes. An unseen test value becomes NaN instead of a new code.
- **Early stopping:** `lgb.early_stopping` on the validation fold with `eval_metric='auc'`, and a high `n_estimators` as the ceiling. v1 uses learning rate 0.05; v2 uses 0.02 with stronger regularisation (`reg_lambda`, `reg_alpha`, `cat_smooth`).

## CatBoost
Second tabular model, used in the v2 blend.
- **`cat_features`:** pass the list of categorical column names to `fit`. CatBoost encodes them itself (ordered target statistics). This matters for `job_role`, which has 25 levels.
- **Early stopping:** `od_type='Iter'`, `od_wait=200`, `use_best_model=True`, with `eval_metric='AUC'`.

## scipy (`rankdata`)
Rank averaging for ROC AUC blends. AUC depends only on the order of scores, not on their scale. Each model's predictions are converted to ranks in [0, 1] and then combined with a weight. The weight is chosen on OOF predictions. This avoids problems from models with different probability calibration.

## TF-IDF (scikit-learn)
Used in Name That LLM v1.
- **`sublinear_tf=True`:** uses `1 + log(tf)`, so long passages and repeated words do not dominate.
- **Two views:** `char_wb` 1-5 grams (punctuation, spacing, formatting habits) and word 1-2 grams (word choice), stacked with `scipy.sparse.hstack`.
- **Vocabulary fitted on train+test text:** this step is unsupervised and uses no labels. It lets the vocabulary cover words from the hidden test prompts.
- `LogisticRegression(C=10, class_weight='balanced')` matches the balanced accuracy metric.

## Kaggle Notebooks (CPU)
Run and version the notebooks and make the submissions. Code competitions have no internet in the submission run, so everything must work from `/kaggle/input`. Name That LLM expects `submission.parquet` with columns `id,model`.

## Chrome
Used to operate the Kaggle UI: import, run, Quick Save, submit and read the leaderboard.

## GitHub
Stores notebooks and documentation, one commit per version together with its README results line.

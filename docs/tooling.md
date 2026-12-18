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
- **Early stopping:** `lgb.early_stopping` on the validation fold with `eval_metric='auc'`, and a high `n_estimators` as the ceiling. v1 uses learning rate 0.05; v2 uses 0.02 with stronger regularisation (`reg_lambda`, `reg_alpha`, `cat_smooth`); v3 uses 6 leaves, learning rate 0.03 and `init_score` from a logistic regression (GLM-start boosting).

## CatBoost
Second tabular model, used in the v2 experiment. Fold 0 reached 0.83576 AUC but took about 40 minutes per fold, so the run was cancelled.
- **`cat_features`:** pass the list of categorical column names to `fit`. CatBoost encodes them itself (ordered target statistics). This matters for `job_role`, which has 25 levels.
- **Early stopping:** `od_type='Iter'`, `od_wait=200`, `use_best_model=True`, with `eval_metric='AUC'`.

## XGBoost
Second boosted-tree model in Playground S6E12 v3.
- **Shallow trees:** `max_depth=3` with `tree_method='hist'`. The data is close to additive, so small trees generalise better than deep ones.
- **`enable_categorical=True`:** string columns are passed as pandas `category`.
- Blended with LightGBM in logit space. The weights are chosen on OOF AUC.

## scipy (`rankdata`)
Rank averaging for ROC AUC blends. AUC depends only on the order of scores, not on their scale. Each model's predictions are converted to ranks in [0, 1] and then combined with a weight. The weight is chosen on OOF predictions. This avoids problems from models with different probability calibration.

## TF-IDF (scikit-learn)
Used in Name That LLM v1 and v3.
- **`sublinear_tf=True`:** uses `1 + log(tf)`, so long passages and repeated words do not dominate.
- **Two views:** `char_wb` 1-5 grams (punctuation, spacing, formatting habits) and word 1-2 grams (word choice), stacked with `scipy.sparse.hstack`.
- **Vocabulary fitted on train+test text:** this step is unsupervised and uses no labels. It lets the vocabulary cover words from the hidden test prompts.
- `LogisticRegression(C=10, class_weight='balanced')` matches the balanced accuracy metric.

## SGDClassifier (scikit-learn)
Used in Name That LLM v3 for one-vs-rest logistic regression on about 485k rows and 700k sparse TF-IDF features.
- `loss='log_loss'`, `alpha=2e-6`, `average=True`, 25 epochs.
- Class-balanced sample weights: each class has the same total weight, and official rows get a 5x boost.
- Chosen because `LinearSVC` took more than 30 minutes per fold at this size.

## Open pool dataset
Name That LLM v3 adds the community dataset [Name That LLM Open Pool](https://www.kaggle.com/datasets/crtproduction/name-that-llm-open-pool) (`crtproduction/name-that-llm-open-pool`, v23, CC BY-SA 4.0) as a data source.
- 482,593 passages from the same 18 models, 87 sources, with a per-row fidelity weight `w`.
- Pool rows are always on the training side. Validation uses `GroupKFold(5)` by `prompt_id` on the official rows only, so the local score stays honest.

## Kaggle Notebooks (CPU)
Run and version the notebooks and make the submissions. Code competitions have no internet in the submission run, so everything must work from `/kaggle/input`. v2 of Name That LLM uses a GPU T4 session. Name That LLM expects `submission.parquet` with columns `id,model`.

## Chrome
Used to operate the Kaggle UI: import, run, Quick Save, submit and read the leaderboard.

## GitHub
Stores notebooks and documentation, one commit per version together with its README results line.

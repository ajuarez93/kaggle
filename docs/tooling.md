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
Used in Name That LLM v1. v3 uses hashed features (see below).
- **`sublinear_tf=True`:** uses `1 + log(tf)`, so long passages and repeated words do not dominate.
- **Two views:** `char_wb` 1-5 grams (punctuation, spacing, formatting habits) and word 1-2 grams (word choice), stacked with `scipy.sparse.hstack`.
- **Vocabulary fitted on train+test text:** this step is unsupervised and uses no labels. It lets the vocabulary cover words from the hidden test prompts.
- `LogisticRegression(C=10, class_weight='balanced')` matches the balanced accuracy metric.

## HashingVectorizer (scikit-learn)
Used in Name That LLM v3. It maps n-grams to a fixed number of columns with a hash, so it needs no vocabulary in memory. v3 uses `char_wb` 2-4 grams (2^19 features) and word 1-2 grams (2^18 features), followed by `TfidfTransformer`. Hashing alone does not save memory if the n-gram range is wide or the row count is large: the matrix for the full 485k-row pool was larger than 10 GB, so v3 also subsamples the pool to 10,000 passages per model.

## SGDClassifier (scikit-learn)
Used in Name That LLM v3 for one-vs-rest logistic regression on about 180k pool rows plus the official rows, with 786k hashed features (2^19 + 2^18).
- `loss='log_loss'`, `alpha=2e-6`, `average=True`, 25 epochs.
- Class-balanced sample weights: each class has the same total weight, and official rows get a 5x boost.
- Chosen because `LinearSVC` took more than 30 minutes per fold at this size.

## Survival analysis (Novartis)
- **XGBoost `survival:cox` label convention:** the label is the time to event. A positive value means the event was observed. A negative value means the observation is censored at that time. For example, `PROGRESSDAY` with `PROGRESS=1` stays positive, and with `PROGRESS=0` it becomes `-PROGRESSDAY`. The prediction is a hazard ratio: higher means higher risk of an earlier event.
- **C-index convention:** Harrell's C-index counts the share of comparable pairs where the patient with the higher predicted risk has the earlier event. It follows `lifelines.utils.concordance_index(PROGRESSDAY, -prediction, PROGRESS)`, so the risk score is negated. The competition computes it per `STUDYTYPE` and averages the two values.
- `lifelines` is not in the Kaggle image, so the notebook has its own C-index function. XGBoost also rejects feature names with `[`, `]` or `<`, so names are sanitised.
- XGBoost `gblinear` with `survival:cox` was tried as a penalised linear Cox model. It gave constant predictions (C-index 0.5000 on every fold) in v1.

## Open pool dataset
Name That LLM v3 adds the community dataset [Name That LLM Open Pool](https://www.kaggle.com/datasets/crtproduction/name-that-llm-open-pool) (`crtproduction/name-that-llm-open-pool`, v23, CC BY-SA 4.0) as a data source.
- 482,593 passages from the same 18 models, 87 sources, with a per-row fidelity weight `w`.
- Pool rows are always on the training side. Validation uses `GroupKFold(5)` by `prompt_id` on the official rows only, so the local score stays honest.

## AWS SageMaker (GPU training)
Used in Name That LLM v4 to fine-tune Qwen3-4B-Base with LoRA when a Kaggle session or the Mac is not enough. Code is in `name-that-llm/sagemaker/`.
- **Account:** AWS profile `kaggle`, region `us-east-1`, account 117331419454. The EC2 GPU quota is 0, but the SageMaker training quota allows 1 GPU instance (`ml.g6e.xlarge`, 1x L40S 48 GB).
- **Launch:** `AWS_PROFILE=kaggle python3 launch.py`. It creates the Training Job with `boto3`, because the installed `sagemaker` SDK v3 has no classic estimators. It uses the Hugging Face PyTorch training DLC (transformers 4.55, PyTorch 2.7.1) and uploads the code as `sourcedir.tar.gz`.
- **Storage:** bucket `kaggle-ajuarez93-117331419454`; data under `ntl-lora/data`, output under `ntl-lora/output`.
- **Logs:** `aws logs tail /aws/sagemaker/TrainingJobs --log-stream-name-prefix <job> --follow`.
- **Result:** `fetch_adapter.py --job <job>` downloads `model.tar.gz` and writes `dataset-metadata.json`. Then `kaggle datasets create -p <folder>` makes the adapter available to the inference notebook.
- Credentials stay in the local AWS profile; none are stored in the repo.

## Kaggle Notebooks (CPU)
Run and version the notebooks and make the submissions. Code competitions have no internet in the submission run, so everything must work from `/kaggle/input`. v2 of Name That LLM uses a GPU T4 session. v4 runs inference only in the notebook (adapter and base model as inputs); training happens on SageMaker. Name That LLM expects `submission.parquet` with columns `id,model`.

## Chrome
Used to operate the Kaggle UI: import, run, Quick Save, submit and read the leaderboard.

## GitHub
Stores notebooks and documentation, one commit per version together with its README results line.

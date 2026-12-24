# Name That LLM

Competition: https://www.kaggle.com/competitions/name-that-llm (closes 2027-01-13)

## Problem

Authorship attribution: given a passage of text, name the LLM that wrote it. There are 18 classes (model names).

## Data

| Item | Value |
|---|---|
| Train | 2,699 passages for 150 prompts |
| Test | about 4,000 hidden passages, on prompts that are not in train |
| Classes | 18 model names |
| Columns used | `id`, `prompt_id`, `text`, `model` (target) |

## Evaluation

Balanced accuracy (mean per-class recall). Code competition: no internet in the submission run. The submission file is `submission.parquet` with columns `id,model`.

## Validation

`GroupKFold(5)` grouped by `prompt_id`. Test prompts are not in train, so a random split would leak prompt-specific topic words and overstate the score. See [workflow](../docs/workflow.md#validation-rules).

## Approach

### v1: TF-IDF + Logistic Regression ([notebook](v1-tfidf-logreg.ipynb))
- Features: TF-IDF `char_wb` 1-5 grams (up to 300,000 features) and word 1-2 grams (up to 200,000), `sublinear_tf=True`, `min_df=2`. The vocabulary is fitted on train+test text (no labels used).
- Model: `LogisticRegression(C=10, class_weight='balanced')`, fitted on all train data for the final prediction.
- CPU only, fast to run. 121,626 features after `min_df`.

### v2: DeBERTa-v3-base fine-tuning ([notebook](v2-deberta-v3-base.ipynb))
- `microsoft/deberta-v3-base` mounted as a Kaggle Model input (community upload "DeBERTa-v3 Plain", base variation), so the run works with internet off.
- 18-way sequence classification head, max length 384, batch 16, AdamW with cosine schedule, fp16 autocast, GPU T4.
- Same grouped 5-fold split as v1; the best epoch per fold (by validation balanced accuracy) predicts the test set, averaged over folds. OOF probabilities are saved for blending.
- Two runs: 4 epochs at lr 2e-5, then 8 epochs at lr 3e-5 with warmup 6%.
- Outcome: 4 epochs at lr 2e-5 gave fold 0 best 0.2519. 8 epochs at lr 3e-5 gave fold 0 best 0.3074. Both are below the TF-IDF baseline, so the run was cancelled.
- Lesson: with only 2,699 labelled rows the encoder cannot beat n-grams. The lever in this competition is more labelled text from the same 18 models.

### v3: open pool + TF-IDF + SGD ([notebook](v3-open-pool-tfidf-sgd.ipynb))
- Extra data: community dataset `crtproduction/name-that-llm-open-pool` (v23, CC BY-SA 4.0): 482,593 passages, 18 models, 87 sources, per-row fidelity weight `w`.
- Features: hashed `char_wb` 2-4 grams (2^19 features) and word 1-2 grams (2^18 features) with `HashingVectorizer`, then `TfidfTransformer`.
- Pool subsample: 10,000 passages per model (180,000 pool rows in total), weighted by the fidelity weight `w`.
- Model: one-vs-rest logistic regression by `SGDClassifier` (`log_loss`, `alpha=2e-6`, averaged, 25 epochs). Class-balanced sample weights: each class has the same total weight, and official rows get a 5x boost.
- Validation: `GroupKFold(5)` by `prompt_id` on the official rows only. Pool rows are always on the training side.
- Optional partial Sinkhorn rebalancing of the test class marginals, chosen on OOF.
- Iterations before the current version ran:
  1. `LinearSVC` on 485k rows was abandoned (more than 30 minutes per fold).
  2. Vocabulary `TfidfVectorizer` over 485k pool rows exhausted the 19.5 GB session memory.
  3. `HashingVectorizer` over the full pool also exceeded memory (the hashed matrix was larger than 10 GB).
  4. Current version: subsample the pool to 10,000 passages per model and hash with small n-gram ranges.
- Outcome: local grouped OOF 0.5105, public 0.438.

### v4: Qwen3-4B-Base + LoRA, trained on SageMaker ([inference notebook](v4-qwen3-lora-inference.ipynb))
- Motivation: v3 (open pool + hashed TF-IDF + SGD) scored 0.438 public. Bronze is around 0.72, and public write-ups say the lever is a decoder LLM fine-tuned on the open pool. So v4 fine-tunes `Qwen/Qwen3-4B-Base` with LoRA.
- Data ([`local/prepare_lora_data.py`](local/prepare_lora_data.py), `--per-class 20000`): 342,012 training pairs = 20,000 open-pool passages per model, sampled by fidelity weight `w`, plus the 2,699 official train rows repeated 3x. Validation: 540 rows = `GroupKFold` fold 0 by `prompt_id` of the official train.
- Format: chat prompt "Which language model wrote this passage? Answer with the model name only. ... Model:"; the completion is the model name. Passages are truncated to 1,500 characters.
- Local attempt: an MLX run (`mlx-community/Qwen3-4B-4bit`, [`local/lora_qwen3_4b.yaml`](local/lora_qwen3_4b.yaml)) started on the M2 Max and was stopped to keep the Mac free. Training moved to AWS.
- Training ([`sagemaker/`](sagemaker/)): SageMaker Training Job on `ml.g6e.xlarge` (1x NVIDIA L40S 48 GB). The EC2 GPU quota of the account is 0, but the SageMaker training quota allows 1 GPU instance. Image: Hugging Face PyTorch DLC (transformers 4.55, PyTorch 2.7.1). The job is created with boto3 because the installed `sagemaker` SDK v3 has no classic estimators.
- Settings: bf16, gradient checkpointing, LoRA r=16, alpha=32, dropout 0.05 on the q, k, v, o, gate, up and down projections (33.0M trainable parameters, 0.81%). Loss on the completion tokens only. AdamW lr 1e-4, cosine schedule with 3% warmup, batch 16, max length 384, 8,000 steps (about 128k examples, 37% of one epoch).
- Validation: every 1,000 steps, rank the 18 class names by summed log-probability on the 540 rows; the best checkpoint is kept.
- Job `ntl-qwen3-4b-lora-20261218-130626` started 2026-12-18 19:21 UTC at 2.15 s/step (about 4.8 h). Training loss went from 3.91 to 0.38 in the first 200 steps.
- Inference ([notebook](v4-qwen3-lora-inference.ipynb)): internet off. Inputs are the Kaggle Model `qwen-lm/qwen-3/transformers/4b-base` and the adapter uploaded as a Kaggle dataset. The LoRA is merged by hand (`W += alpha/r * B@A`), so `peft` is not required. For each test passage the 18 class names are scored by summed log-probability as the completion, then Sinkhorn 0.25 rebalancing as in v3, then argmax gives `submission.parquet`.
- Ops: data mirrored to `s3://kaggle-ajuarez93-117331419454/ntl-lora/data`, output in `.../ntl-lora/output`. [`sagemaker/fetch_adapter.py`](sagemaker/fetch_adapter.py) downloads `model.tar.gz` and writes `dataset-metadata.json` for `kaggle datasets create`.
- Status: training in progress. Validation balanced accuracy and public score pending.

### v5: ensemble of v3 and v4 ([notebook](v5-ensemble-v3-v4.ipynb))
- Code competition: the hidden test replaces `test.csv` only in the scoring run, and the saved outputs of the v3 and v4 kernels cover the 3 public dummy rows. So v5 recomputes both models: the v3 final fit (CPU, about 12 min) and v4 scoring (T4), then blends them.
- Blend: `log p = 0.5 * log p_v4 + 0.5 * log p_v3`, softmax, partial Sinkhorn 0.5. Fitted on the 540 held-out rows (fold 0), with v3's fold-0 OOF and the v4 adapter, which never saw those prompts. 0.6056 against 0.5222 (v3) and 0.5148 (v4). Prompt bootstrap: mean 0.606, 5th percentile 0.576. Weights 0.4-0.6 and Sinkhorn 0.25-1.0 all give 0.60-0.61.
- Kaggle run (3 public rows): reproduces the v3 and v4 test arrays exactly. Not submitted yet.

### v8: blend of v6b and v3, then prompt-group assignment ([notebook](v8-blend-v6b-v3.ipynb), push folder [`v8-kernel/`](v8-kernel/))
- Second final-submission candidate next to v6b. v6b (Qwen3-8B-Base cut to 24 layers, LoRA r16, classification head, then one-author-per-prompt assignment; see the [public write-up](v6-public-writeup.ipynb)) and v3 (open pool + hashed TF-IDF + SGD) read the text differently, so a geometric blend of their probabilities helps a little, as v5 did for v3 + v4.
- Code competition, so the kernel recomputes both models on the hidden test like v5 did (the saved v6b and v3 outputs cover the 3 public rows only): the v3 final fit on CPU (about 12 min), then v6b scoring on the GPU, then `log p = W * log p_v6b + (1 - W) * log p_v3`, then the same prompt-group recovery (TF-IDF, SVD 200, average-linkage cosine 0.65) and Hungarian assignment as v6b on the blended log-probabilities. No Sinkhorn. Kernel `ajuarez93/ntl-v8-blend-v6b-v3` (private, internet off, GPU). Inputs: competition data, `crtproduction/name-that-llm-open-pool`, `ajuarez93/ntl-qwen3-8b-cls-v6`, Kaggle Model `qwen-lm/qwen-3` 8b-base, and `ajuarez93/ntl-v6-artifacts` (OOF arrays for the charts).
- Weight fitted on the out-of-fold predictions of the 2,699 official rows (same `GroupKFold(5)` folds for both models; v6 OOF logits from the fold adapters, v3 OOF from [`local/v3_oof_by_fold.py`](local/v3_oof_by_fold.py)). Balanced accuracy before the group step:

  | rows | v3 alone | v6 alone | w = 0.70 | w = 0.85 (used) | w = 0.90 | best |
  |---|---|---|---|---|---|---|
  | fold 0 (540 rows) | 0.5222 | 0.6278 | 0.6537 | 0.6352 | 0.6463 | 0.6537 at w = 0.70 |
  | all 5 folds (2,699 rows) | 0.5053 | 0.6387 | 0.6446 | 0.6457 | 0.6483 | 0.6483 at w = 0.90 |

- `W = 0.85` was chosen: the fold-0 curve is noisy (0.654 at 0.70, 0.644 at 0.72, 0.635 at 0.79), the all-rows curve is flat from 0.70 to 0.95 (0.645 to 0.648), and 0.85 is best once the group assignment runs on top: 18 per prompt 0.781 (v6) to 0.808 (blend; 0.805 at w = 0.90), 8 per prompt 0.694 to 0.708, 4 per prompt 0.633 to 0.650. Local gains of this size (0.01 before the group step, 0.015 to 0.03 after it) are inside the local/public gap seen so far, so the blend is a candidate, not a sure gain.
- Kaggle run (3 public rows): reproduces the v6b logits and the v3 probabilities of the earlier kernels. Submitted 2026-12-22: **public 0.589** (v6b 0.577), the gain the local OOF predicted; candidate for the second final selection.

### Superseded: blend of v1 and v2 ([notebook](v3-blend-tfidf-deberta.ipynb))
- Weighted average of the v1 and v2 OOF probabilities. Superseded by the open-pool v3 because v2 did not beat v1. The file stays in the repo.

## Results

| Version | What changed | Local metric (grouped OOF balanced accuracy) | Public LB | Date |
|---|---|---|---|---|
| v1 | TF-IDF char + word, Logistic Regression | 0.3438 | 0.339 | 2026-12-17 |
| v2 | DeBERTa-v3-base, 4 epochs lr 2e-5 (fold 0: 0.2519), then 8 epochs lr 3e-5 (fold 0: 0.3074). Cancelled | fold 0 only, below v1 | not submitted | 2026-12-17 |
| v3 | Open pool subsampled to 10,000 passages per model + hashed char 2-4 / word 1-2 TF-IDF + SGD logistic regression, Sinkhorn 0.25 | 0.5105 (raw 0.5005; folds 0.463, 0.478, 0.504, 0.541, 0.518) | 0.438 | 2026-12-18 |
| v4 | Qwen3-4B-Base + LoRA (r=16) fine-tuned on 342,012 pairs (open pool 20,000 per model + official rows 3x), 8,000 steps on SageMaker `ml.g6e.xlarge`, then 400 steps on the official rows; scored by class-name log-probability, Sinkhorn 0.25 | 0.5074 (540 held-out rows, fold 0) | 0.535 | 2026-12-19 |
| v5 | Geometric blend of v3 and v4 (weight 0.5 each in log space), Sinkhorn 0.5, both models recomputed in the notebook | 0.6056 (540 held-out rows, fold 0; v3 alone 0.5222, v4 alone 0.5148) | pending | 2026-12-19 |
| v8 | Geometric blend of v6b and v3 (weight 0.85 on v6b in log space), then the v6b prompt-group assignment; both models recomputed in the notebook | 0.6457 on all 2,699 OOF rows before the group step (v6 alone 0.6387; fold 0: 0.6352 against 0.6278); 0.808 after the assignment with full groups (v6b 0.781) | **0.589** | 2026-12-22 |

Context on 2026-12-17: v1 ranked 8931 of about 10,100. Top public score 0.842, tenth place 0.816.

## Public write-up notebook

[`v6-public-writeup.ipynb`](v6-public-writeup.ipynb) explains the whole path (v1 to v6b) with charts: version progression local versus public, per-fold and per-class results of the v6 classifier, confusion matrices, the v6 + v3 blend curve, the v7 check, and the prompt-group recovery sweep (threshold versus balanced accuracy and ARI for 18, 8 and 4 passages per prompt). It runs on Kaggle CPU in under a minute with internet off: it reads the competition data and the small private dataset `ajuarez93/ntl-v6-artifacts` ([`artifacts-ds/`](artifacts-ds/): OOF logits of v6, OOF probabilities of v3, fold reports of v6 and v7, the v4 fold-0 scores, sweep tables). The 8B model is not run there; its code appears in cells guarded by `RUN_MODEL = False`. The kernel is pushed from [`public-kernel/`](public-kernel/) (`ajuarez93/name-that-llm-qwen3-8b-classifier-prompt-groups`, private until published). [`local/build_writeup_artifacts.py`](local/build_writeup_artifacts.py) rebuilds the artifact folder from the local adapter folders and reports; `artifacts-ds/README.md` lists every file.

## Notes

- Kaggle CPU sessions have 19.5 GB RAM. About 500k documents do not fit with large n-gram ranges, so v3 subsamples the pool and hashes.
- Per-class recall is printed in the notebook to show which models are confused with each other.

## Next ideas

- Tune `C` and the n-gram ranges with the grouped CV.
- Add style features: passage length, punctuation counts, list and heading markers.
- Calibrate the SGD probabilities, or ensemble separate char and word models.
- Check for a gap between grouped CV and the public score before heavier models.
- After v4: if the LoRA adapter scores well, try more steps (the run covers 37% of one epoch) or a larger base model.

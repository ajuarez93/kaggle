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
- Status: running, results pending.

### Superseded: blend of v1 and v2 ([notebook](v3-blend-tfidf-deberta.ipynb))
- Weighted average of the v1 and v2 OOF probabilities. Superseded by the open-pool v3 because v2 did not beat v1. The file stays in the repo.

## Results

| Version | What changed | Local metric (grouped OOF balanced accuracy) | Public LB | Date |
|---|---|---|---|---|
| v1 | TF-IDF char + word, Logistic Regression | 0.3438 | 0.339 | 2026-12-17 |
| v2 | DeBERTa-v3-base, 4 epochs lr 2e-5 (fold 0: 0.2519), then 8 epochs lr 3e-5 (fold 0: 0.3074). Cancelled | fold 0 only, below v1 | not submitted | 2026-12-17 |
| v3 | Open pool subsampled to 10,000 passages per model + hashed char 2-4 / word 1-2 TF-IDF + SGD logistic regression, Sinkhorn 0.25 | 0.5105 (raw 0.5005; folds 0.463, 0.478, 0.504, 0.541, 0.518) | 0.438 | 2026-12-18 |

Context on 2026-12-17: v1 ranked 8931 of about 10,100. Top public score 0.842, tenth place 0.816.

## Notes

- Kaggle CPU sessions have 19.5 GB RAM. About 500k documents do not fit with large n-gram ranges, so v3 subsamples the pool and hashes.
- Per-class recall is printed in the notebook to show which models are confused with each other.

## Next ideas

- Tune `C` and the n-gram ranges with the grouped CV.
- Add style features: passage length, punctuation counts, list and heading markers.
- Calibrate the SGD probabilities, or ensemble separate char and word models.
- Check for a gap between grouped CV and the public score before heavier models.

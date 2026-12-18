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
- First attempt with 4 epochs at lr 2e-5 was undertrained (fold 0: 0.25). Rerun with 8 epochs, lr 3e-5, warmup 6%.

### v3: blend ([notebook](v3-blend-tfidf-deberta.ipynb))
- Weighted average of the v1 and v2 probabilities; the weight is chosen on the shared grouped OOF.

## Results

| Version | What changed | Local metric (grouped OOF balanced accuracy) | Public LB | Date |
|---|---|---|---|---|
| v1 | TF-IDF char + word, Logistic Regression | 0.3438 | 0.339 | 2026-12-17 |
| v2 | DeBERTa-v3-base, 8 epochs, lr 3e-5 | pending | pending | pending |
| v3 | Blend v1 + v2 on OOF | pending | pending | pending |

Context on 2026-12-17: top public score 0.842, tenth place 0.816.

## Notes

- Per-class recall is printed in the notebook to show which models are confused with each other.

## Next ideas

- Tune `C` and the n-gram ranges with the grouped CV.
- Add style features: passage length, punctuation counts, list and heading markers.
- Try a linear SVM or a calibrated ensemble of the char and word models.
- Check for a gap between grouped CV and the public score before heavier models.

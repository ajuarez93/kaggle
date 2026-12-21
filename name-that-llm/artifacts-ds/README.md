# Name That LLM: v6 write-up artifacts

Small files that let the public write-up notebook (`v6-public-writeup.ipynb`) rebuild every chart on CPU without running the 8B model.
All arrays are aligned with `official_rows.csv` (2,699 official train rows; `fold` = GroupKFold(5) by `prompt_id`; `label` = index into `classes.json`).

| File | What it is |
|---|---|
| `official_rows.csv` | id, prompt_id, label, fold of the 2,699 official rows (text is joined from the competition `train.csv`) |
| `classes.json` | the 18 class names, sorted |
| `oof_logits_v6.npy` | out-of-fold logits of the v6 classifier (Qwen3-8B-Base, 24 layers, LoRA r16, classification head), 2699 x 18 |
| `oof_report_v6.json` | per-fold balanced accuracy after stage 1 (open pool only) and after stage 2 (official rows), and the training arguments |
| `oof_report_v7_s2_2ep.json`, `oof_report_v7_s2_3ep.json` | the two v7 runs (longer stage 1), fold 0 only |
| `v3_oof_probs.npy` | out-of-fold probabilities of the v3 model (open pool + hashed TF-IDF + SGD) on the same folds, 2699 x 18 |
| `v3_rho_sweep.csv` | v3 OOF balanced accuracy when the external pool gets a share rho of each class weight |
| `v4_valid_fold0.json` | v4 (Qwen3-4B LoRA) class-name log-likelihood scores on the 540 fold-0 rows |
| `group_sweep.csv` | prompt-group recovery sweep on the v6 OOF logits: threshold vs clusters, ARI and balanced accuracy for 18, 8 and 4 passages per prompt |
| `versions.json` | local and public scores per submitted version |

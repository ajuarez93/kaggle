# PetFinder.my · AI Fur Good — PawTrust

Hackathon (no leaderboard): build a **live digital fundraising system backed by data science** for PetFinder.my,
shelters and rescuers. Judged on a 100-point rubric: Data Science 30, Impact & Viability 30, Functionality & UX 20,
Operating Cost 10, Writeup & Video 10. Deadline 2027-02-28 23:59 UTC; the live demo must stay online through judging
(about 2027-04-30). Competition: https://www.kaggle.com/competitions/petfinder-ai-fur-good

## Concept: a trust layer for rescue appeals

Small rescuers in Malaysia fundraise with vet-bill screenshots on social media. In January 2024 scammers copied real
appeals and several shelters had their bank accounts frozen. PawTrust lets a rescuer publish an appeal for one animal
(photos, description, cost items, clinic); the system computes **explainable trust signals**, donors pay specific
items, funds are earmarked to a **verified clinic** and the ledger is public. A **photo coach** (Pawpularity model)
helps the rescuer pick the cover photo before publishing.

Trust is a set of explicit, hand-weighted rules (not a trained score): reused photo (block), species mismatch
(block), anomalous text (review), implausible cost (review), unverified clinic (block payout), new account (limits).
The rules are validated on a labelled set of 60 synthetic scenarios and reported as a confusion matrix per rule.

## Data science (all trained in the public Kaggle notebook, exported to ONNX)

| # | Component | Data / labels | Target metric |
|---|---|---|---|
| 1 | Photo coach | Pawpularity, 9,912 photos, real scores | RMSE ≤ 18.5 (target SD ≈ 20.6) |
| 2 | Urgency (long-stay risk) | Adoption Prediction, 14,993 profiles, real `AdoptionSpeed` | QWK ≥ 0.40, AUC(not adopted at 100 days) ≥ 0.75 |
| 3 | Reused-photo detector | 68k photos; real duplicates by `PetID` and across datasets + strong augmentations | recall@1 ≥ 0.95 at FP ≤ 1% |
| 4 | Text anomaly | 15k real descriptions (EN/MS/ZH) vs documented scam templates, folds split by template | AUC 0.85–0.95 on unseen templates |
| 5 | Species check | Real `Type` labels | accuracy ≥ 0.97 |
| 6 | Cost plausibility | Published Malaysian vet price ranges | rule, reported as such |

Validation groups by `RescuerID` (profiles) and by template (text). Feature extractor: EfficientNet-B0 (ImageNet),
1,280-d embeddings; it beat MobileNetV3-small (576-d) on every head (see Results). The duplicate index uses PCA-128
int8 vectors and lives server-side so it grows with every new appeal.

## Results so far (v1 and v2, 2026-12-18/19)

| Component | Metric | Result | Target | Status |
|---|---|---|---|---|
| 1 Photo coach | RMSE, ridge on EfficientNet-B0 embedding, 5-fold CV | 18.33 (18.32 with the 12 composition flags; LightGBM 18.25; MobileNetV3 18.87; mean baseline 20.59) | ≤ 18.5 | Met |
| 2 Urgency, form only | QWK / AUC(not adopted at 100 days), GroupKFold(5) by `RescuerID` | 0.3826 / 0.7421 | QWK ≥ 0.40, AUC ≥ 0.75 | Below target |
| 2 Urgency, form + coach score | QWK / AUC | 0.4064 / 0.7550 | QWK ≥ 0.40, AUC ≥ 0.75 | Met |
| 3 Reused-photo detector, exact duplicates | recall@1 on 2,000 real exact pairs | 0.9965 | ≥ 0.95 at FP ≤ 1% | Met |
| 3 Reused-photo detector, light edits | recall@1, 1,500 photos × 5 edits | flip 1.000, watermark 1.000, colour 0.998, JPEG q40 0.997 | ≥ 0.95 at FP ≤ 1% | Met |
| 3 Reused-photo detector, strong crop | recall@1, 60% centre crop | 0.750 | ≥ 0.95 at FP ≤ 1% | Gap |
| 3 Reused-photo detector, false positives | non-duplicate queries at cosine 0.92 | FP 0.73% (0.90: 1.5%, 0.88: 2.1%) | FP ≤ 1% | Met at 0.92 |
| 4 Text anomaly | AUC on unseen templates | not started | 0.85–0.95 | Pending (S3) |
| 5 Species check | accuracy / AUC, logistic regression (C = 0.05), GroupKFold by `RescuerID` | 0.9797 / 0.997 (MobileNetV3 0.956) | ≥ 0.97 | Met |
| 6 Cost plausibility | rule | not started | rule | Pending |

Details by notebook:

- **v1**: 58,311 adoption photos and 9,912 Pawpularity photos embedded with two ImageNet backbones. PCA-128 on the
  EfficientNet embeddings keeps 70% of the variance. The ImageNet dog+cat probability mass ("petness") has a 5th
  percentile of 0.156, used as the no-pet threshold. ONNX: `effb0_features.onnx` 16.0 MB fp32 (max abs diff vs PyTorch
  3e-6), MobileNetV3-small 3.7 MB.
- **v2 urgency**: LightGBM on the appeal-form fields plus the coach score of the first photo; QWK thresholds tuned
  out-of-fold (Nelder-Mead). Top features by gain: Breed1, Age, coach_score, desc_len, Sterilized, Quantity, State,
  Breed2, desc_words, PhotoAmt. Majority baseline: QWK 0, AUC 0.5.
- **v2 duplicates**: index of 68,223 photos (PCA-128 → L2 → int8) plus a 64-bit pHash (DCT 32×32). Identical pHash finds
  3,430 real exact-duplicate pairs, 1,537 of them across the two datasets (median pixel difference 0.2/255, so they are
  identical). For non-duplicate queries (all photos of the same pet removed from the index) the nearest other animal has
  a median cosine of 0.732 and a 99th percentile of 0.912. Another shot of the same animal is top-1 in 36% of cases;
  this near-duplicate signal is reported separately. At cosine 0.92, recall is 0.981 (exact), 0.999 (flip, watermark),
  0.948 (colour), 0.877 (JPEG q40) and 0.029 (60% crop).

## Lessons

- **EfficientNet-B0 over MobileNetV3-small**: +0.5 RMSE on the coach and +2.4 points of species accuracy, for 12 MB more
  in the browser model.
- **Dynamic int8 quantization is unsafe for these CNN embeddings**: cosine to the fp32 embedding fell to 0.12
  (EfficientNet-B0) and 0.33 (MobileNetV3). int8 is rejected; fp16 is next (about 8 MB, which fits the model budget).
- **The coach score adds +0.024 QWK** (0.3826 → 0.4064) and +0.013 AUC to urgency, and is what moves it over the target.
- **Strong crops need multi-crop indexing**: one embedding per photo misses a 60% crop (recall 0.029 at the 0.92
  threshold). Next: also index an 80% centre crop per photo and use pHash Hamming distance as a second signal.
- `onnxruntime` is not in the Kaggle image and has to be pip-installed in the notebook.

## Architecture (near-zero cost)

Static React front on S3 + CloudFront with onnxruntime-web (WASM) for in-browser inference (≤ 8 MB of models), one
Python Lambda behind API Gateway, DynamoDB single-table, Cognito for rescuer/clinic/admin accounts, Stripe Checkout in
test mode (MYR). Hosting + inference target: < 2 USD per 1,000 monthly active users.

## Plan (spec in Orquestra, AJU-61)

S1 embeddings, photo coach, species · S2 urgency, duplicates, ONNX · S3 text model, scenarios, video script, front MVP
· S4 backend, payments, deploy · S5–S6 clinic panel, sponsor, draft video, tests · S7–S8 notebook, writeup, final
video; **submission on 2027-02-12**, final resubmission before 02-28.

## Files

- `v1-embeddings-coach-species.ipynb` — Kaggle GPU notebook: image embeddings for both datasets, photo coach, species
  classifier, PCA for the duplicate index, ONNX export.
- `v2-urgency-duplicates.ipynb` — Kaggle GPU notebook: urgency model (LightGBM) and reused-photo detector (int8 index,
  pHash, augmentation and false-positive evaluation).
- `artifacts/` — small exported heads and evaluation numbers: `coach_ridge.json`, `species_logreg.json`,
  `urgency_meta.json`, `dup_eval.json`. Large outputs (embeddings, ONNX models, the duplicate index) stay as Kaggle
  kernel outputs and are not committed.

Status and scores are kept current in this file as versions close.

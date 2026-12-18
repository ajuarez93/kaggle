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

Validation groups by `RescuerID` (profiles) and by template (text). Feature extractor: MobileNetV3-small
(ImageNet), 576-d embeddings; the duplicate index uses PCA-128 int8 vectors and lives server-side so it grows with
every new appeal.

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

Status and scores are kept current in this file as versions close.

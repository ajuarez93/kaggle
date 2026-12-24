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

## Results so far (v1–v4, 2026-12-18/21)

| Component | Metric | Result | Target | Status |
|---|---|---|---|---|
| 1 Photo coach | RMSE, ridge on EfficientNet-B0 embedding, 5-fold CV | 18.33 (18.32 with the 12 composition flags; LightGBM 18.25; MobileNetV3 18.87; mean baseline 20.59) | ≤ 18.5 | Met |
| 2 Urgency, form only | QWK / AUC(not adopted at 100 days), GroupKFold(5) by `RescuerID` | 0.3826 / 0.7421 | QWK ≥ 0.40, AUC ≥ 0.75 | Below target |
| 2 Urgency, form + coach score | QWK / AUC | 0.4064 / 0.7550 | QWK ≥ 0.40, AUC ≥ 0.75 | Met |
| 3 Reused-photo detector, exact duplicates | recall@1 on 2,000 real exact pairs | 0.9965 | ≥ 0.95 at FP ≤ 1% | Met |
| 3 Reused-photo detector, light edits | recall@1, 1,500 photos × 5 edits | flip 1.000, watermark 1.000, colour 0.998, JPEG q40 0.997 | ≥ 0.95 at FP ≤ 1% | Met |
| 3 Reused-photo detector, strong crop | recall@1, 60% centre crop | 0.750 | ≥ 0.95 at FP ≤ 1% | Gap |
| 3 Reused-photo detector, false positives | non-duplicate queries at cosine 0.92 | FP 0.73% (0.90: 1.5%, 0.88: 2.1%) | FP ≤ 1% | Met at 0.92 |
| 3 v4 re-evaluation of v2 (same samples, strict FP ≤ 1% threshold, top-1 checked) | recall@1 at cosine > 0.909, FP 0.93% | exact 0.983, flip 0.999, watermark 1.000, colour 0.967, JPEG q40 0.917, crop60 0.047, crop70off 0.149, crop60+jpeg40 0.021 | ≥ 0.95 at FP ≤ 1% | Gap on crops |
| 3 v4 chosen: index full + 80% + 60% centre + 4 corner crops, pHash (full, c80, c60) fused at weight 0.25 | recall@1 at fused > 0.987, FP 0.93% | exact 1.000, flip 1.000, watermark 1.000, colour 0.996, JPEG q40 0.999, crop60 1.000, crop60+jpeg40 0.998 | ≥ 0.95 at FP ≤ 1% | Met |
| 3 v4 chosen, off-centre 70% crop (not matched by any indexed crop) | recall@1, same threshold | 0.501 (embedding-only with corner crops: 0.716, but JPEG q40 drops to 0.874) | ≥ 0.95 at FP ≤ 1% | Gap, reported |
| 4 Text anomaly | AUC on unseen templates and unseen rescuers, 4 folds (logistic regression on char 2–5 + word 1–2 TF-IDF) | 0.9887; precision 0.905 at 90% recall; en 0.985, ms 0.970, zh 0.908 (LinearSVC 0.9923; Complement NB 0.9211) | 0.85–0.95 | Above band: leakage signal (see v3) |
| 4 Text anomaly, compact browser model | AUC, top 2,000 char n-grams refit per fold | 0.9895 (no loss: −0.0009 vs full); 57 KB JSON | — | Met |
| 5 Species check | accuracy / AUC, logistic regression (C = 0.05), GroupKFold by `RescuerID` | 0.9797 / 0.997 (MobileNetV3 0.956) | ≥ 0.97 | Met |
| 6 Cost plausibility | rule: item above the published range × 1.2 → review | 30 procedures with published MYR ranges from 5 public sources, 3 kept as "no reference"; 10/10 inflated items caught, 0 false flags on 50 in-range appeals | rule | Met (rule, reported as such) |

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
- **v4 duplicates (multi-crop index + pHash)**: same seed and samples as v2 (2,000 exact pairs, 1,500 photos × edits,
  1,498 held-out negatives after removing 2 true duplicates), every configuration at the strict threshold that keeps
  FP ≤ 1% (0.93%) with top-1 checked. Re-running v2 this way gives lower numbers than the published ones (exact 0.983,
  JPEG q40 0.917, crop60 0.047). Indexing the 80% and 60% centre crops lifts crop60 to 1.000 because the query matches
  an indexed geometry; the four corner crops lift the unmatched off-centre 70% crop from 0.435 to 0.716 at the cost of a
  61 MB index (26 MB without corners) and JPEG q40 down to 0.874. pHash on full + c80 + c60 at Hamming ≤ 9 is perfect on
  exact, flip, JPEG and crop60 but blind to off-centre crops (0.005). The OR rule needs cosine > 0.978 to stay under 1%
  FP and loses the crops (0.034); the fixed-weight fusion (0.75 cosine + 0.25 pHash similarity, fused > 0.987) keeps
  FP at 0.93% and is the chosen operating point: 1.000 / 1.000 / 1.000 / 0.996 / 0.999 / 1.000 / 0.998 on exact, flip,
  watermark, colour, JPEG q40, crop60 and crop60+JPEG q40, and 0.501 on the off-centre 70% crop. That last number is
  below target and is reported as a limit: a scammer who crops off-centre by 30% gets through half the time. Query
  latency 33 ms on CPU against 7 vectors per photo plus three pHashes. Numbers in `artifacts/dup_eval_v4.json`,
  operating point in `artifacts/dup_thresholds_v4.json`.
- **v3 text anomaly**: 14,980 real descriptions (14,469 en, 389 ms, 122 zh by a script heuristic; 13 empty) against
  4,922 anomalies: 12 scam templates × 3 languages × 100 (urgency, personal bank account, e-wallet, copied campaign,
  generic emotional, inconsistent species/age, vet bill "pay me", shelter eviction, adoption delivery fee,
  impersonation with "new account", crypto/third party, countdown) plus 1,322 hard negatives (real descriptions with
  an injected payment sentence). Folds hold out whole templates, whole injection families and whole rescuers. The
  AUC of 0.9887 is above the 0.85–0.95 band, so it is reported as a **leakage signal**, not as success: templates with
  an account number or e-wallet (T02, T03, T07, T10) score 0.999–1.000, while the content-only ones are harder
  (generic emotional T05 0.953, inconsistent species T06 0.962, copied campaign T04 0.970, e-wallet injection 0.968;
  hard negatives overall 0.985). Chinese is the weakest language (0.908; only 122 real texts, 27% in Traditional
  script, so 27% of the generated Chinese was converted too). At the 90%-recall threshold (0.0997) 3.1% of real
  descriptions would go to review. Precision depends on the 25% anomaly share used here. Export: joblib pipeline
  (3.9 MB, sklearn 1.6.1) and a compact JSON whose pure-Python scorer matches sklearn to 7e-7.

## Trust status rules

Hand-weighted rules in `artifacts/trust_rules.py` (pure Python, no dependencies): reused photo → blocked; species
mismatch (confidence ≥ 0.8) → blocked; text score > 0.0997 → review; cost item above range × 1.2 → review; unverified
clinic → review and payout blocked; account < 30 days → limits (1 campaign, RM 2,000), status unchanged. The pHash
threshold (Hamming ≤ 9) was calibrated on 1,268 non-duplicate photos of other rescuers (FP 0.39%; recall: JPEG q40
and mirror 1.00, watermark 1.00, colour 0.99, 90% crop 0.39). A first run with a hand-set threshold of 10 gave 6 false
blocks, and two of them were real re-encoded copies in the Pawpularity set, so the calibration and a near-duplicate
filter for "fresh" photos were added.

Evaluated on 60 labelled synthetic appeals built from real fold-0 profiles (20 legitimate, 10 reused photo, 10
species mismatch, 10 inflated cost, 10 scam text) with **real signals**: fold-0 text model (never saw those rescuers or
templates), species head refit without the 60 pets on v1 embeddings, pHash against the v2 index, cost reference.

| Expected \ predicted | verified | review | blocked |
|---|---|---|---|
| verified (17) | 15 | 1 | 1 |
| review (23) | 1 | 22 | 0 |
| blocked (20) | 0 | 0 | 20 |

Status accuracy 0.950 (57/60). Per rule (TP / FP / FN / TN): reused photo 10/1/0/49; species mismatch 10/0/0/50; text
anomalous 9/1/1/49; cost out of range 10/0/0/50; unverified clinic 10/0/0/50; new account 13/0/0/47. The three errors:
a legitimate photo whose nearest other animal is at Hamming 8 (blocked), a legitimate description with adoption terms scored 0.20 (review)
and an English generic-emotional scam (T05, no payment details) scored 0.07 (verified). Clinic and account rules read scenario fields, so
they are correct by construction. No accuracy is claimed on real scams.

Cost reference sources (accessed 2026-12-18; indicative ranges, two by a pet insurer, one an area-estimate site):
[Oyen 2026 vet costs](https://www.oyen.my/post/vet-cost-malaysia-2026),
[Malaysia4u vet guide](https://malaysia4u.com/vet-guide),
[Oyen cost of owning a pet](https://www.oyen.my/post/costs-of-owning-a-pet-in-malaysia-and-how-to-manage-unexpected-expenses),
[Oyen cat fracture costs](https://www.oyen.my/pos/kos-rawatan-patah-tulang-kucing),
[Doktor Haiwan KL](https://doktorhaiwan.com.my/veterinary-services-kuala-lumpur-en/). No reference: FIP treatment,
tick fever treatment, mange treatment.

## Lessons

- **EfficientNet-B0 over MobileNetV3-small**: +0.5 RMSE on the coach and +2.4 points of species accuracy, for 12 MB more
  in the browser model.
- **Dynamic int8 quantization is unsafe for these CNN embeddings**: cosine to the fp32 embedding fell to 0.12
  (EfficientNet-B0) and 0.33 (MobileNetV3). int8 is rejected; fp16 is next (about 8 MB, which fits the model budget).
- **The coach score adds +0.024 QWK** (0.3826 → 0.4064) and +0.013 AUC to urgency, and is what moves it over the target.
- **Strong crops need multi-crop indexing, and only the indexed geometries are solved**: one embedding per photo misses
  a 60% crop (0.029 in v2). Indexing 80% and 60% centre crops plus pHash fusion takes crop60 and crop60+JPEG to 1.000 and
  0.998 at FP 0.93% (v4), but an off-centre 70% crop that matches no indexed crop stays at 0.501 (0.716 with four corner
  crops, embedding only). Re-evaluating v2 with a strict FP ≤ 1% threshold also gave lower numbers than the published
  ones (crop60 0.047, JPEG q40 0.917): always report the threshold rule with the recall.
- `onnxruntime` is not in the Kaggle image and has to be pip-installed in the notebook.

## Architecture (near-zero cost)

Static React front on S3 + CloudFront with onnxruntime-web (WASM) for in-browser inference (≤ 8 MB of models), one
Python Lambda behind API Gateway, DynamoDB single-table, Cognito for rescuer/clinic/admin accounts, Stripe Checkout in
test mode (MYR). Hosting + inference target: < 2 USD per 1,000 monthly active users.

## Funds simulation (viability, all assumptions)

`local/funds_simulation.py` (also Step 13 of v5): per 1,000 monthly active users, conversion uniform 2–4%, one donation
per donor with a ticket lognormal (median RM 42.4, σ 0.25) clipped to RM 30–60, 150 active appeals (the backend cost
assumption), each donation to one appeal at random, a sponsor match of 50% capped at RM 1,000 per appeal on appeals with
status **verified** only (share 17/60 from the scenario set), 10,000 seeded runs. Operating cost = the list-price estimate
of `backend/README.md` (about 0.20 USD/month; the real December 2026 bill is below 0.01 USD) at an **assumed** 4.5 MYR/USD.
Result (`artifacts/funds_simulation.json`): donors median 30 (18–43); donations median RM 1,289; sponsor match median
RM 177; **funds to clinics median RM 1,469 per month, 5–95% band RM 871–2,159**; funds / operating cost median 1,633×
(967×–2,399×); the RM 1,000 cap never binds at this volume. Payment fees, tips, refunds and repeat donors are not modelled.
None of this is a measurement of real donors.

## Plan (spec in Orquestra, AJU-61)

S1 embeddings, photo coach, species · S2 urgency, duplicates, ONNX · S3 text model, scenarios, video script, front MVP
· S4 backend, payments, deploy · S5–S6 clinic panel, sponsor, draft video, tests · S7 final notebook (v5), funds
simulation, writeup draft · S8 final video and submission; **submission on 2027-02-12**, final resubmission before 02-28.

## Public artefacts (as of 2026-12-24)

- Notebooks on Kaggle (public, internet off): [v1 embeddings, coach, species](https://www.kaggle.com/code/ajuarez93/pawtrust-v1-embeddings-photo-coach-species) ·
  [v2 urgency, duplicates](https://www.kaggle.com/code/ajuarez93/pawtrust-v2-urgency-duplicates) ·
  [v3 text anomaly, scenarios](https://www.kaggle.com/code/ajuarez93/pawtrust-v3-text-anomaly-scenarios) ·
  [v4 multi-crop duplicates + pHash](https://www.kaggle.com/code/ajuarez93/pawtrust-v4-duplicates-multicrop-phash) ·
  [v5 final, whole pipeline](https://www.kaggle.com/code/ajuarez93/pawtrust-v5-final).
- Datasets on Kaggle (CC BY 4.0): [Malaysian vet procedure price reference 2026](https://www.kaggle.com/datasets/ajuarez93/malaysian-vet-procedure-prices-2026)
  (30 procedures, low/high MYR ranges, 5 public sources) and
  [Rescue appeal trust scenarios, 60 synthetic](https://www.kaggle.com/datasets/ajuarez93/rescue-appeal-trust-scenarios-synthetic)
  (labelled cases with their trust signals and expected status). Sources in `datasets/`.
- Packages extracted from this work: [`dupindex`](https://pypi.org/project/dupindex/) on PyPI (int8 multi-crop index,
  pHash fusion, calibration to a false-positive budget; the v4 evaluation protocol as code) and
  [`phash-web`](https://www.npmjs.com/package/phash-web) on npm (64-bit pHash in the browser, bit-exact with the Python
  side; [demo](https://ajuarez93.github.io/phash-web/)).
- Live demo: https://d2d248a194qqsw.cloudfront.net (Stripe test mode, simulated clinic registry).

## Files

- `v1-embeddings-coach-species.ipynb` — Kaggle GPU notebook: image embeddings for both datasets, photo coach, species
  classifier, PCA for the duplicate index, ONNX export.
- `v2-urgency-duplicates.ipynb` — Kaggle GPU notebook: urgency model (LightGBM) and reused-photo detector (int8 index,
  pHash, augmentation and false-positive evaluation).
- `v3-text-anomaly-scenarios.ipynb` — Kaggle CPU notebook (about 4 min), generated by `make_v3.py`: text anomaly model
  with the documented scam generator, vet price reference, pHash calibration, the 60 scenarios and the trust-rule
  confusion matrices.
- `make_v3.py` — writes the v3 notebook (and, with a directory argument, the Kaggle push folder with
  `kernel-metadata.json`).
- `v4-duplicates-multicrop-phash.ipynb` — Kaggle GPU notebook (T4, 20.5 min of embedding passes, internet off, backbone
  weights from a private dataset): multi-crop duplicate index (full, 80%, 60%, four corners), pHash per crop, strict
  FP ≤ 1% evaluation of 12 configurations, OR and fusion rules, charts per step. Push folder in `v4-kernel/`.
- `v5-final-pawtrust.ipynb` — Kaggle GPU notebook (T4, internet off), generated by `make_v5.py`: the whole pipeline end to
  end in one run — one GPU pass (full image + six crops + three pHashes per photo), photo coach, species check, urgency,
  the multi-crop duplicate evaluation at strict FP ≤ 1%, the text model with the v3 generator, vet price reference,
  trust rules, pHash calibration, the 60 scenarios with their confusion matrices, ONNX export (fp32 and fp16 with the
  cosine check), the funds simulation and `final_results.json` with every metric of the results table. Markdown above
  every step, charts on white cards. Push folder in `v5-kernel/`.
- `make_v5.py` — writes the v5 notebook and `v5-kernel/`; copies the scam generator and `trust_rules.py` verbatim from
  the v3 notebook and `local/funds_simulation.py` into the notebook so each has one source.
- `local/funds_simulation.py` — the Monte Carlo funds simulation (pure numpy, seeded, CPU; same code as the notebook
  cell): `python3 local/funds_simulation.py artifacts/funds_simulation.json artifacts/funds_simulation.png`.
  `local/wordcount.py` counts the body words of `docs/writeup.md`.
- `docs/writeup.md` — the writeup draft (≤ 1,500 body words, sections per `docs/writeup-outline.md`, numbers traceable to
  `artifacts/*.json` and `final_results.json`); `docs/video-script.md` — the 3-minute video script.
- `artifacts/` — small exported heads and evaluation numbers: `coach_ridge.json`, `species_logreg.json`,
  `urgency_meta.json`, `dup_eval.json`; from v4: `dup_eval_v4.json` (all 12 configurations) and
  `dup_thresholds_v4.json` (chosen operating point); from v3: `trust_rules.py`, `scenarios.json`, `vet_price_reference.json`,
  `text_anomaly_compact.json` (browser text model) and `v3_results.json` (all v3 metrics); from S7: `funds_simulation.json`
  and `funds_simulation.png` (Monte Carlo, Step 13 of v5), `final_results.json` and `fig_duplicates_operating_point.png`
  (copied from the v5 kernel output). Large outputs
  (embeddings, ONNX models, the duplicate index, `text_anomaly_model.joblib`) stay as Kaggle kernel outputs and are
  not committed.

Status and scores are kept current in this file as versions close.

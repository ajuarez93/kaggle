# PawTrust: a trust layer for rescue fundraising appeals

*PetFinder.my · AI Fur Good — category: Budget Deployment.* Live demo: https://d2d248a194qqsw.cloudfront.net · Notebook: https://www.kaggle.com/code/ajuarez93/pawtrust-v5-final · Video: [YOUTUBE_URL]

## 1. Problem

In January 2024 scammers in Malaysia copied real rescue appeals, photo by photo, and asked donors to pay into their own accounts; the pattern was reported by The Star. Several shelters had their bank accounts frozen while the complaints were sorted out. Small rescuers fundraise on social media because that is where donors are: a photo of the animal, a screenshot of the vet bill and a bank account number in the caption. Nothing in that format tells a donor whether the photo is new, whether the bill is plausible or whether the money reaches a clinic. Once a few copied appeals are exposed, donors stop trusting every appeal. The cost of a scam is not only the money taken; it is the money honest rescuers no longer receive.

## 2. What PawTrust does

PawTrust is a fundraising layer for small rescuers, built on PetFinder.my data. A rescuer publishes one appeal per animal: photos, a description, itemised vet costs and the clinic. Before publishing, a **photo coach** scores the photos and suggests the cover. The system then computes six explainable **trust signals**: reused photo, species mismatch, anomalous text, implausible cost, unverified clinic and new account, each with a one-line reason the rescuer can act on. Donors pay for specific items; funds are earmarked to a **verified clinic**; every donation, sponsor match and payout is on a public **ledger**.

Rescuers create appeals from a phone; donors pay for an item and read the ledger; clinics claim and verify their registration and request payouts; the admin sees the appeals in review or blocked and the rule that fired. Payments run in Stripe test mode and the clinic registry is fictional; the data, labels and models are real.

## 3. Data and validation design

Two PetFinder.my datasets. Adoption Prediction: 14,993 profiles with 58,311 photos and the real `AdoptionSpeed` label; it feeds the urgency model, the species check, the text model and the duplicate index. Pawpularity: 9,912 photos with real scores; it trains the photo coach. Validation groups by `RescuerID` wherever it exists, so no model is scored on a rescuer it saw in training; the text folds also hold out whole scam templates.

One image representation serves every photo task: ImageNet EfficientNet-B0 pooled features (1,280-d), chosen over MobileNetV3-small in v1 because it won every head (coach RMSE 18.33 vs 18.87; species accuracy 0.980 vs 0.956) for 12 MB more in the browser.

There is no trained "trust score": labels for real scams do not exist in this data, so trust is a short list of hand-weighted rules on six measured signals, validated on labelled scenarios. The rules are the product; the models are the signals.

## 4. Models and results

**Photo coach.** Ridge on the embedding, 5-fold CV: RMSE 18.33 against a do-nothing baseline of 20.59 (`coach_ridge.json`): the suggested cover is a better guess than the mean.

**Species check.** Logistic regression on the embedding, GroupKFold by rescuer: accuracy 0.980, AUC 0.997 (`species_logreg.json`). A declared cat whose photos are confidently a dog is blocked.

**Urgency.** LightGBM on the appeal-form fields: QWK 0.3826 and AUC 0.7421 for "not adopted at 100 days". Adding the coach score of the first photo lifts it to QWK 0.4064 and AUC 0.7550 (`urgency_meta.json`): the coach score moves it over target.

**Reused photo.** In v2 one vector per photo caught exact copies and light edits but a 60% centre crop in only 2.9% of cases at 1% false positives (`dup_eval.json`). v4 indexes seven crops per photo and three perceptual hashes, and fuses the two scores. At FP 0.93% on 1,498 held-out non-duplicates (`dup_eval_v4.json`, `dup_thresholds_v4.json`): exact 1.000, mirror 1.000, watermark 1.000, colour 0.996, JPEG q40 0.999, 60% crop 1.000, 60% crop + JPEG 0.998. The crop numbers are high because the index contains a crop of that geometry; an **off-centre 70% crop that matches no indexed crop is caught 0.501** of the time, the number for an adversary who crops freely.

**Text anomaly.** Logistic regression on char and word n-grams, four folds on unseen templates and rescuers: AUC 0.9887, precision 0.905 at 90% recall (`v3_results.json`). This is **above the 0.85–0.95 band and is reported as a leakage signal**, not as success: templates with an account number or e-wallet score 0.999–1.000, content-only templates are harder (generic emotional 0.953, inconsistent species 0.962, copied campaign 0.970) and Chinese is weakest (0.908, 122 real texts). The browser runs a compact 2,000-n-gram model, 57 KB, AUC 0.9895 (`text_anomaly_compact.json`).

**Cost rule.** Each item is compared with published Malaysian vet prices (30 procedures, five sources, `vet_price_reference.json`); an item above the range × 1.2 goes to review. On the scenarios it caught 10 of 10 inflated items with 0 false flags on 50 in-range appeals.

| Component | Data and labels | Validation | Metric | Result | Target | Status |
|---|---|---|---|---|---|---|
| Photo coach | Pawpularity, 9,912 photos, real scores | 5-fold CV | RMSE | 18.33 (baseline 20.59) | ≤ 18.5 | Met |
| Urgency, form only | Adoption Prediction, 14,993 profiles, `AdoptionSpeed` | GroupKFold(5) by rescuer | QWK / AUC | 0.3826 / 0.7421 | ≥ 0.40 / ≥ 0.75 | Below |
| Urgency, form + coach | same | same | QWK / AUC | 0.4064 / 0.7550 | ≥ 0.40 / ≥ 0.75 | Met |
| Reused photo, exact | 2,000 real exact pairs | FP ≤ 1%, top-1 checked | recall@1 | 1.000 | ≥ 0.95 | Met |
| Reused photo, light edits | 1,500 photos × edits | same | recall@1 | flip 1.000, watermark 1.000, colour 0.996, JPEG q40 0.999 | ≥ 0.95 | Met |
| Reused photo, strong crop | same | same | recall@1 | crop60 1.000; off-centre 70% 0.501 | ≥ 0.95 | Gap on unmatched crop |
| Reused photo, false positives | 1,498 held-out non-duplicates | fused score > 0.987 | FP rate | 0.93% | ≤ 1% | Met |
| Text anomaly | 14,980 real texts vs 4,922 synthetic | 4 folds, unseen templates and rescuers | AUC | 0.9887 (en 0.985, ms 0.970, zh 0.908) | 0.85–0.95 | Above band (leakage signal) |
| Text anomaly, compact | same | same | AUC | 0.9895, 57 KB | — | Met |
| Species check | 58,311 photos, real `Type` | GroupKFold(5) by rescuer | accuracy / AUC | 0.980 / 0.997 | ≥ 0.97 | Met |
| Cost rule | 30 published ranges | 60 scenarios | caught / false flags | 10/10, 0 on 50 | rule | Reported as rule |

*Table: results of notebooks v1–v4; values from `artifacts/*.json`. The v5 notebook reruns the pipeline end to end; its numbers are in `final_results.json`.*

![Recall against false-positive rate, 60% centre crop and off-centre 70% crop, v2 baseline vs the v4 operating point](../artifacts/fig_duplicates_operating_point.png)

*Figure: recall on the 60% centre crop (matched geometry) and on the off-centre 70% crop (unmatched) against the false-positive rate; v2 baseline, best embedding configuration and the chosen fusion. Threshold fused > 0.987 at FP 0.93%; index 63 MB (seven int8 vectors and three hashes per photo).*

## 5. Trust rules on 60 scenarios

The 60 appeals are synthetic but built from real fold-0 profiles: real descriptions, real photos, cost items drawn from the published ranges. Twenty are legitimate; ten re-upload an indexed photo after an edit; ten declare the wrong species; ten inflate one cost item; ten carry a scam template text. The signals are real: the fold-0 text model (which never saw those rescuers or templates), the species head refit without the 60 pets, the pHash match against the index, the cost reference. Clinic verification and account age are scenario fields.

| Expected \ predicted | verified | review | blocked |
|---|---|---|---|
| verified (17) | 15 | 1 | 1 |
| review (23) | 1 | 22 | 0 |
| blocked (20) | 0 | 0 | 20 |

Status accuracy 0.950, 57 of 60 (`v3_results.json`). The three errors: a legitimate photo whose nearest other animal sits at pHash distance 8 (blocked); a legitimate description with adoption terms scored 0.20 (review); an English generic-emotional scam with no payment details scored 0.07 (verified). **No accuracy is claimed on real scams.**

## 6. Product and UX

The flow is: create appeal → photo coach → trust panel → publish → donate per item → ledger. The create form has three steps (animal and photos, costs and clinic, review). Each photo tile shows the coach score as a ring and the species chip; a duplicate banner appears when the photo matches the index. The trust panel lists one row per rule with its reason ("Spay: RM 4,200 is above the published range RM 80–1,500"). A **review** appeal is published with an amber chip and goes to the admin queue; a **blocked** appeal is hidden from donors and cannot be paid out; an unverified clinic keeps donations in escrow until it verifies. Card payments go through Stripe Checkout in test mode with a visible banner; the other methods are marked simulated. The ledger is public, filterable and exportable. Pages are mobile first, with EN and MS labels and 44-px controls.

## 7. Architecture and cost

The front is a static site (S3 + CloudFront) that runs the models in the browser with onnxruntime-web: EfficientNet-B0 in fp16 (about 8 MB), the ridge and logistic heads as JSON dot products, the compact text model and the pHash check. One small Python function serves the duplicate index (seven int8 vectors and three hashes per photo, 63 MB), appeals and the ledger; one DynamoDB table; Cognito; Stripe in test mode.

At list prices for 1,000 monthly users (20 page views and 25 API calls each, 450 photo analyses): S3 0.04 USD, API Gateway 0.03, DynamoDB 0.14; CloudFront, Lambda, Cognito and logs within free tiers — **about 0.20 USD per month** (0.30 after the API Gateway free tier) against a target of 2 USD. The demo stack's December 2026 bill is under 0.01 USD. Inference runs on the donor's device and costs nothing: the Budget Deployment case.

A seeded Monte Carlo (`funds_simulation.json`: conversion 2–4%, tickets RM 30–60, 150 appeals, 50% sponsor match capped at RM 1,000 on verified appeals, 10,000 runs) gives a median RM 1,469 per month to clinics (5–95% band RM 871–2,159), about 1,600 times the operating cost at an assumed 4.5 MYR per USD. Every input is an assumption, printed in the notebook.

## 8. What is simulated and what is real

**Simulated:** payments (Stripe test mode); the clinic verification registry (fictional numbers in the Malaysian Veterinary Council format); the scam texts (12 documented templates × 3 languages, fictitious names and accounts); the 60 scenarios; account ages; the funds simulation. **Real:** the two datasets, their labels, the exact duplicates found in them, every model, every metric and the notebooks that produce them.

## 9. Limits and next steps

Real scams are unlabelled, so nothing here measures detection of real fraud; the text AUC above the band is a property of the generator. The urgency model is just above target. An off-centre 70% crop that matches no indexed geometry is caught half the time (0.501 at FP 0.93%; 0.716 with the embedding alone and four corner crops, at the cost of JPEG recall). Chinese is the weakest language of the text model, with 122 real texts. The pHash threshold was calibrated on 1,268 non-duplicate photos only.

Next: a pilot with one shelter and its clinics; onboarding of real clinic registrations; a feedback loop in which every appeal flagged for review and resolved by an admin becomes a labelled example, the first real scam labels.

## 10. Reproducibility and credits

Notebooks v1–v4 built the components; v5 reruns all six and writes `final_results.json`. Heads, thresholds and metrics are in `artifacts/`; the price reference and the 60 scenarios are public Kaggle datasets; the duplicate index is `dupindex` on PyPI and the browser pHash is `phash-web` on npm. Data: PetFinder.my Adoption Prediction and Pawpularity, through the competition. MIT licence.

<!-- word count: 1498 (body text; headings, tables, captions and the figure are not counted) -->

# PawTrust · writeup outline (≤ 1,500 words)

Budget: 1,450 words of body text plus two tables and one figure (tables and captions are not counted). Each section
states the rubric criteria it serves: **DS** Data Science 30 · **IMP** Impact & Viability 30 · **UX** Functionality &
UX 20 · **COST** Operating Cost 10 · **WR** Writeup & Video 10. Category: Budget Deployment.

| # | Section | Words | Rubric | Must contain |
|---|---|---|---|---|
| 1 | Problem | 130 | IMP, WR | January 2024 copied-appeal scams in Malaysia (The Star); frozen shelter accounts; why small rescuers fundraise on social media with vet-bill screenshots; the cost of lost donor trust. |
| 2 | What PawTrust does | 150 | IMP, UX | One appeal per animal; six explainable trust signals; funds earmarked to a verified clinic; public ledger; photo coach before publishing. One paragraph on who uses it (rescuer, donor, clinic, admin). Link to the live demo. |
| 3 | Data and validation design | 170 | DS | PetFinder.my Adoption Prediction (14,993 profiles, 58,311 photos, real `AdoptionSpeed`), Pawpularity (9,912 photos, real scores). GroupKFold by `RescuerID`; text folds hold out whole templates and rescuers. EfficientNet-B0 ImageNet embeddings (1,280-d) chosen over MobileNetV3-small with numbers. Why there is no trained "trust score": labels for scams do not exist, so trust is a set of rules validated on labelled scenarios. |
| 4 | Models and results | 330 | DS | The results table (see below) with one sentence per row on what the metric means for a user. Photo coach RMSE 18.33 vs 20.59 baseline. Species 0.980. Urgency QWK 0.406 / AUC 0.755, and that the coach score is what moves it over target. Reused photo: v2 gap on 60% crop (0.029 at FP 1%), v4 multi-crop index and pHash, final numbers at FP ≤ 1% per edit, with the matched/unmatched crop distinction stated plainly. Text anomaly AUC 0.989 reported as a leakage signal with the per-template breakdown; compact 57 KB browser model. Cost rule: 10/10 inflated items caught, 0 false flags on 50. |
| 5 | Trust rules on 60 scenarios | 120 | DS, IMP | How the 60 synthetic appeals were built from real fold-0 profiles with real signals; the 3×3 confusion matrix; status accuracy 0.950; the three errors described; the sentence "no accuracy is claimed on real scams". |
| 6 | Product and UX | 150 | UX | The flow: create appeal → photo coach → trust panel → publish → donate per item (Stripe test mode) → ledger. Each signal has a one-line reason the rescuer can act on. Mobile first; EN/MS labels; what happens on "review" and "blocked". |
| 7 | Architecture and cost | 150 | COST, IMP | Static front with onnxruntime-web (WASM), ≤ 8 MB of models (fp16 EfficientNet-B0, ridge and logistic heads as JSON, compact text model); one small Python function for the duplicate index (int8 vectors + pHash, size in MB from v4) and the ledger; single table; auth; Stripe test mode. Cost line: < 2 USD per 1,000 monthly active users, with the per-item breakdown. Why this is the Budget Deployment category. |
| 8 | What is simulated | 80 | WR, IMP | Payments (test mode), clinic verification registry, scam texts (12 documented templates × 3 languages), the 60 scenarios, account age. What is real: data, labels, models, notebooks. |
| 9 | Limits and next steps | 120 | WR, DS | Real scams unlabelled; urgency just above target; an off-centre 70% crop that matches no indexed geometry is caught half the time (v4: 0.501 at FP 0.93%; 0.716 embedding-only); Chinese text weakest (122 real texts); pHash FP calibrated on 1,268 photos only. Next: shelter pilot, clinic onboarding, feedback loop on flagged appeals. |
| 10 | Reproducibility and credits | 50 | WR | Four public notebooks (v1–v4), artifacts in the repo, data credits: PetFinder.my Adoption Prediction, Pawpularity. Licence. |

Total body: 1,450 words.

## Results table (goes in section 4, not counted)

Columns: component · data and labels · validation · metric · result · target · status. One row per component (photo
coach, urgency ×2, reused photo ×3 — exact, light edits, strong crop —, false positives, text anomaly ×2, species, cost
rule). Values copied from `artifacts/*.json`; the v4 duplicate rows from `artifacts/dup_eval_v4.json`.

## Figure (section 4, not counted)

One chart from v4: recall on the 60% crop and on the off-centre 70% crop against the false-positive rate, v2 baseline
vs the recommended v4 configuration, with the 1% budget marked. Caption states the threshold and the index size.

## Style rules

- Every number has a source notebook and a validation scheme next to it; nothing is estimated.
- "Verified" for clinics and signals; never "certified".
- Credit only datasets (PetFinder.my Adoption Prediction, Pawpularity); no other participant's work is used or named.
- Simulated elements are named as such in sections 2, 6 and 8, not only in 8.
- British spelling, short sentences, one idea per paragraph.

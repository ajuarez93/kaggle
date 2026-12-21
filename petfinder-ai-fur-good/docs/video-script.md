# PawTrust · video script (≤ 3 minutes)

Purpose: the judges' first filter. One viewing has to answer "what problem, what works, what is measured, what is
simulated, what it costs". Voice-over: 419 words (about 2:50 at a calm 150 words per minute). All numbers are
cross-validated results from the public Kaggle notebooks v1–v4; nothing is estimated. Screen recordings come from the
live demo (static site, ONNX in the browser).

Rubric mapping: **DS** Data Science (30) · **IMP** Impact & Viability (30) · **UX** Functionality & UX (20) ·
**COST** Operating Cost (10) · **WR** Writeup & Video (10). Category: **Budget Deployment** (ONNX in the browser,
static hosting, inference cost ≈ 0).

## Shot list

| # | Time | On screen | Voice-over | Rubric |
|---|---|---|---|---|
| 1 | 0:00–0:15 | Black card, then a redacted Facebook appeal with a vet-bill photo; a second identical copy slides in beside it with a different bank account. Caption: "Malaysia, January 2024 (The Star)". | In January 2024, scammers in Malaysia copied real rescue appeals, photo by photo, and asked for money into their own accounts. Donors lost trust and several shelters had their bank accounts frozen. | IMP, WR |
| 2 | 0:15–0:30 | PawTrust logo over the home page. Three words appear: "appeal · signals · ledger". | PawTrust is a fundraising layer for small rescuers, built on PetFinder.my data. Every appeal carries explainable trust signals, every ringgit is earmarked to a verified clinic, and the ledger is public. | IMP, UX |
| 3 | 0:30–0:50 | Screen recording: rescuer creates an appeal (species, age, cost items, clinic). Uploads three photos; the **photo coach** ranks them and suggests the cover. Overlay: "RMSE 18.33 vs 20.6 baseline". | A rescuer creates an appeal in under two minutes. The photo coach scores each photo with a model trained on the Pawpularity set: root-mean-square error 18.33 against a do-nothing baseline of 20.6, and it suggests the cover photo. It runs in the browser, with ONNX. | DS, UX |
| 4 | 0:50–1:15 | The appeal page. Trust panel fills in one signal at a time: species check, reused photo, text, cost, clinic, account age. Each signal has a one-line reason. | Before publishing, six signals are computed. Species check: 98.0% accuracy. Reused photo: the picture is compared with 68,000 indexed photos by multi-crop embedding and perceptual hash, so cropped or recompressed copies are found. Text anomaly: a model trained on 15,000 real descriptions flags scam-template language. Cost: each item against published Malaysian vet prices. The clinic must be verified. New accounts get limits. | DS, UX |
| 5 | 1:15–1:30 | Side by side: the real appeal, and a scammer's copy with the photo mirrored and re-saved. The copy is blocked with the reason "photo already used in appeal #…". | Here is the January 2024 pattern. The copy is mirrored and recompressed; it is still caught, and the appeal is blocked, with the original it matches. | DS, IMP |
| 6 | 1:30–1:50 | Donor view: cost items with progress bars; "Pay for the X-ray, RM 180". Stripe Checkout in **test mode** (visible banner). Public ledger page updates. | A donor pays for a specific item. Payments run in Stripe test mode for the demo; the flow is real, the money is not. Funds are earmarked to the clinic, and the public ledger shows every transaction and every payout. | UX, IMP |
| 7 | 1:50–2:15 | Results table from the notebook, rows highlighted as they are read. | What is measured, with real labels and group-aware cross-validation: coach RMSE 18.33; species accuracy 0.980; urgency, the risk of a long stay, quadratic kappa 0.406 and AUC 0.755 on a 15,000-profile set; reused photo recall 1.000 on exact copies and 60% centre crops at 0.9% false positives, 0.50 on off-centre crops; text anomaly AUC 0.989 on unseen templates, which we report as a leakage signal, not as success; and on 60 labelled scenarios, the trust rules reach 0.950 status accuracy. | DS, WR |
| 8 | 2:15–2:35 | Architecture card: static site + ONNX in the browser, one small function, one table, Stripe test mode. A cost line: "< 2 USD per 1,000 monthly users". | Inference runs in the browser, so it costs nothing. The static site, one serverless function and one table come to under two US dollars per thousand monthly users: the Budget Deployment category. | COST |
| 9 | 2:35–2:50 | Plain card titled "What is simulated / what is not". Two columns. | What is simulated: payments, clinic verification, the scam texts and the sixty scenarios. What is real: the data, the labels, the models and the public notebooks that produce every number you saw. | WR, IMP |
| 10 | 2:50–3:00 | Closing card: "Limits" with three lines; then the URL. | Limits: no accuracy is claimed on real scams, the urgency model is just above target, and a crop that is not in the index geometry is harder to catch. The writeup has the numbers; the notebooks have the code. | WR |

Word count of the voice-over column: 419 (target ≤ 420).

## Production notes

- Every number on screen is read from `artifacts/*.json` (v1–v4) at edit time; no rounding beyond three decimals.
- Shot 5 shows a horizontally mirrored copy re-saved as JPEG quality 40, two of the light edits v4 catches at 1.000
  (flip) and 0.999 (JPEG q40); in the browser demo the pHash check catches it. The 60% centre crop (0.998 in v4) is not
  reproducible by the browser-only mock, and an off-centre 70% crop is caught half the time (0.501): both are named as
  limits in the writeup, not in the video.
- Shot 5 uses a photo from the public PetFinder.my Adoption Prediction set and a synthetic second appeal; no real
  scammer content is shown.
- Shot 1 cites the news coverage (The Star, January 2024) with the publication name on screen; no victim is named.
- The Stripe test-mode banner stays visible in shot 6 so nobody mistakes the demo for a live payment.
- Data credits in the end card: PetFinder.my Adoption Prediction, PetFinder.my Pawpularity Contest. No other
  participant's work is used.
- Recording: 1920×1080, 30 fps, system font, dark theme of the app; captions burned in for silent viewing.

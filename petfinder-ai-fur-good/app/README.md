# PawTrust front-end MVP (S3)

A light website where a rescuer publishes an appeal for one animal (photos, story, itemised vet costs, clinic), the
browser computes **explainable trust signals**, a donor funds specific items (payment **simulated** in this build),
money is earmarked to a **verified clinic**, and the ledger is public. Part of the PetFinder.my "AI Fur Good"
hackathon entry; the data science behind each signal is in `../README.md` and the notebooks.

## Run

```bash
npm install
npm run fetch-models      # puts the 8 MB ONNX model in public/models/ (gitignored); see below
npm run dev               # http://localhost:5173
npm run build && npm run preview
npm run lint              # ESLint 9 flat config
```

The onnxruntime-web WASM runtime is served by Vite from `node_modules` (aliased `?url` imports, see `vite.config.js`).
Without the model file the app still runs: the photo coach and species check degrade with a visible notice (see
"What degrades").

Stack: React 19, Vite 6, react-router-dom 7, lucide-react, onnxruntime-web 1.31 (WASM, single thread). Plain JSX, no
TypeScript, no state library, no backend. Static hosting: S3 + CloudFront with 403/404 → `/index.html` (SPA routes).

## Pages

| Route | What |
|---|---|
| `/` | Feed of 12 demo appeals with trust-state chips and per-item progress; filter by status; "how trust works" strip |
| `/new` | Create appeal in four steps: photos (photo coach ranks them, suggests the cover, checks reuse), details (species, story with live scam-pattern score, demo account-age control), cost items (procedure list from the vet price reference + free text, live range check), clinic (fixtures with verified flag). Live trust panel on the side |
| `/appeal/:id` | Appeal page: gallery, story, trust panel with one-line explanations, donate flow (pick items, FPX / DuitNow / e-wallet **simulated**, 5% tip to PetFinder.my optional, 50% sponsor match on verified appeals, **simulated**), clinic box |
| `/ledger` | Public ledger: date, appeal, item, type, amount, clinic, receipt hash. Redacted per PDPA 2010: never a donor or rescuer name, email or document; rescuers by alias |
| `/admin` | Minimal alerts list (blocked / review / limited appeals with the rule reasons) and "reset demo data" |

Works at 390 px and desktop. Inputs have labels, focus is visible, images have alt text, status is never colour-only.

## Trust rules (port of `../artifacts/trust_rules.py`)

`src/lib/trustRules.js` keeps the same thresholds and order: reused photo (pHash Hamming ≤ 9) → **blocked**; species
mismatch at ≥ 80% confidence → **blocked**; text score > 0.099721 → **review**; cost item above published range × 1.2 →
**review**; unverified clinic → **review** + payout held in escrow; account < 30 days → limits (1 active appeal, goal ≤
RM 2,000). `scripts/check-text-scorer.mjs` proves the JS text scorer and rules against the Python reference on the 60
labelled scenarios plus 5 extra strings: max |JS − Python| = 1.4e-17 on the text score, 0 status mismatches.

Signals in the browser (`src/lib/`):

- `textAnomaly.js`: char_wb 2–5 n-gram TF-IDF (sublinear tf, l2) + logistic regression from `text_anomaly_compact.json` (57 KB).
- `embedder.js` + `preprocess.js` + `resample.js`: EfficientNet-B0 features through onnxruntime-web. Preprocessing
  reproduces torchvision's `ImageClassification` on PIL images (resize shorter side to 256 with PIL bilinear semantics,
  centre crop 224 with Python rounding, ImageNet normalisation). Verified on 34 competition photos: cosine between the
  JS embedding (fp16 model, pure-JS JPEG decode) and the Python embedding (fp32 ONNX, PIL) ≥ 0.9989 (target ≥ 0.99).
- `heads.js`: ridge photo coach (Pawpularity 0–100, CV RMSE 18.33) and logistic species head (`p_cat`, mean over the
  photos, CV accuracy 0.98) from `coach_ridge.json` / `species_logreg.json`.
- `phash.js`: 64-bit DCT pHash identical to v2 (PIL 'L' conversion, 32×32 LANCZOS, orthonormal DCT, median of the 63
  AC coefficients), queried as uploaded and mirrored. On the 34 demo photos the JS hash equals the Python hash on 32
  and differs by ≤ 2 bits on 2 (JPEG decoder differences). The index here is only the demo fixtures' hashes; the real
  68k-photo index is server-side in S4.
- Cost plausibility: `vet_price_reference.json` (30 procedures, 5 public Malaysian sources, accessed 2026-12-18).

## Model files

`public/models/effb0_features_fp16.onnx` is **not committed**. Source: Kaggle kernel
`ajuarez93/pawtrust-v1-embeddings-photo-coach-species`, output `effb0_features.onnx` (fp32, 16.0 MB, opset 17, input
`image` [N,3,224,224], output `embedding` [N,1280]). The fp16 copy (weights fp16, I/O float32, 8.0 MB) was produced with
`onnxconverter_common.float16.convert_float_to_float16(model, keep_io_types=True)`; cosine to the fp32 embedding on 34
photos: min 0.99997, mean 0.99999 (threshold 0.999). `scripts/fetch-models.sh` downloads the kernel output and converts
if needed. In onnxruntime-web WASM the fp16 model runs at the same speed as fp32 (about 40–70 ms per photo on a laptop)
because the CPU kernels cast internally; the win is the 8 MB download. The coach and species heads both expect the
EfficientNet-B0 1,280-d embedding (`"backbone": "effb0"`).

## Demo photos

The 34 photos in `public/demo/` come from the PetFinder.my Adoption Prediction competition data (use in demos permitted
by the competition staff), downscaled to 900 px. Credit: PetFinder.my Adoption Prediction dataset (Kaggle); no
individual is credited or identified. The appeal texts are hand-written for each fixture (`scripts/demo-copy.json`);
names, aliases, locations, clinics, sponsor and the ledger are fictional. Photos and cost items still come from the v3
scenarios. `scripts/build-fixtures.mjs` regenerates `src/data/demoCampaigns.json` from the scenarios, the reference
numbers and that copy file, so a regeneration keeps the texts.

## What is simulated / not real

- Payments: the pay button records a ledger entry and returns a locally generated receipt hash. No provider is called.
  Stripe Checkout in test mode comes in S4.
- Sponsor match (50%, cap RM 1,000 per appeal) and the sponsor itself are fictional.
- Clinics and their registration numbers are fictional; "verified" is a fixture flag.
- Accounts: no login. "Account age" is a demo slider in the create form (Cognito in S4).
- Persistence: localStorage in this browser only (`pawtrust.db.v1`). "Reset demo data" on `/admin` restores the fixtures.
- Reused-photo index: only the demo fixtures' hashes plus appeals created in this browser.
- Receipt hashes are random placeholders; S4 uses the SHA-256 of the provider receipt.

## What degrades

- Model file missing or fails to load → notice in the photo step and in the trust panel; photos are still checked for
  reuse by pHash; coach score and species show "not scored" / "could not be read" and the species rule passes.
- localStorage unavailable → in-memory only for the session.
- Very old browsers without `createImageBitmap`/`OffscreenCanvas` are not supported (canvas fallback exists for
  OffscreenCanvas only).

## Mock API contract (for S4)

`src/api/index.js` is the only module the pages call. Replace each body with a `fetch` to the Lambda API; keep the shapes.

| Function | S4 endpoint | Returns |
|---|---|---|
| `listClinics()` | `GET /clinics` | `[{id, name, city, state, verified, registration}]` |
| `getSponsor()` | `GET /sponsor` | `{id, name, matchRate, capPerCampaignMyr, note}` |
| `listProcedures()` | `GET /procedures` | `[{key, label, species, low, high, unit}]` |
| `listCampaigns()` / `getCampaign(id)` | `GET /campaigns`, `GET /campaigns/:id` | `Campaign` (below) |
| `getPhotoIndex()` | `POST /photos/check {hash}` instead | `{hamming, matched, campaignId}` |
| `getMe()` / `setAccountAgeDays()` | `GET /me` (Cognito) | `{alias, accountAgeDays, activeCampaigns}` |
| `createCampaign(payload)` | `POST /campaigns` | `Campaign`; the server recomputes all signals |
| `donate({campaignId, allocations:[{itemId, amount_myr}], tipMyr, method, sponsorMatch})` | `POST /donations` → Stripe Checkout | `{receiptHash, entries: LedgerEntry[]}` |
| `getLedger()` | `GET /ledger` | `LedgerEntry[]` (already redacted) |

```
Campaign = { id, name, species: 'cat'|'dog', location, rescuerAlias, accountAgeDays, createdAt, description,
  photos: [{ file, width, height, coach, p_cat, hamming, matched }], cover,
  items: [{ id, name, procedure|null, amount_myr, raised_myr }], clinicId, status: 'open'|'closed' }
LedgerEntry = { id, campaignId, itemId|null, kind: 'donation'|'sponsor_match'|'tip', amount_myr, date, clinicId|null,
  receiptHash, method }
```

Trust status is derived client-side from `Campaign` with `evaluateCampaign()` (`src/lib/trustEval.js`); in S4 the
server stores the same result and the client only displays it.

## Verification scripts

- `node scripts/check-text-scorer.mjs <expected.json>` — text scorer and rules vs Python (expected file produced by a
  small Python script that imports `../artifacts/trust_rules.py`).
- Embedding / pHash / heads check: Python reference (torchvision + onnxruntime + PIL) vs the JS pipeline run in Node
  with `jpeg-js`; numbers above. Both scripts live in the session scratch folder and are not part of the app.

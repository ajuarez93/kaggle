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

## API modes

`src/api/index.js` is the only module the pages call. It picks one of two implementations at build time from
`VITE_API_BASE`:

| Mode | When | Data | Auth | Payments |
|---|---|---|---|---|
| **mock** (default) | `VITE_API_BASE` unset or empty | In-memory + localStorage (`pawtrust.db.v1`), seeded from `src/data/demoCampaigns.json`; trust computed in the browser with `evaluateCampaign()` | None (demo account-age slider) | All simulated |
| **remote** | `VITE_API_BASE` set | `src/api/remote.js`: `fetch` client for every route in `../backend/API.md`; the server's stored `trust` is displayed (`trustFor()` in `src/lib/trustEval.js`) | Cognito hosted UI with PKCE (`src/lib/auth.js`, no SDK): rescuers sign in to create an appeal, admins to reset; donors never sign in | Card through Stripe Checkout (test mode); FPX / DuitNow / e-wallet stay simulated and labelled so |

What changes in remote mode, page by page:

- `/new`: shows a **Sign in** button until there is an ID token in `sessionStorage`. Each photo still gets the instant
  browser preview (coach, species, pHash against the fixture hashes) while the file goes `POST /photos/upload-url` →
  `PUT` to the presigned URL → `POST /photos/analyze`; the server `PhotoAnalysis` (coach, `p_cat`, `duplicate`) then
  replaces the preview values, and the step cannot advance until every photo has a `photoId`. Publishing sends
  `CreateCampaign` (`photoIds` + `cover`, no data URLs); the server recomputes all signals and returns `trust`.
  The account-age slider calls `PATCH /me`, which the API only accepts with `DEMO_MODE=true`.
- `/appeal/:id` (also `/campaign/:id`, Stripe's success URL): `POST /donations` with `method: 'card'` returns
  `{checkoutUrl, sessionId}` and the page redirects to Stripe; on return with `?session=…` it polls
  `GET /donations/{sessionId}` every 2 s for up to 60 s and shows the receipt (`receiptHash`, entries). Any
  `{receiptHash, entries}` answer (other methods, or Stripe keys absent) renders as today with the SIMULATED tag.
  Entries with `held: true` show "held (clinic pending verification)" here and on `/ledger`.
- `/admin`: the list is public; "Reset demo data" needs an admin sign-in (`POST /admin/reset`).
- Photos: the API returns `{photoId, url}` instead of `{file}`; `photoSrc()`/`coverSrc()` in `src/lib/format.js`
  accept both. A relative `url` (`/media/<key>`) is prefixed with `VITE_MEDIA_BASE` when set.

### Run against a deployed stack

```bash
cp .env.example .env.local      # gitignored
# fill in: VITE_API_BASE, VITE_COGNITO_DOMAIN, VITE_COGNITO_CLIENT_ID
#          VITE_COGNITO_REDIRECT (default: <origin>/auth/callback), VITE_MEDIA_BASE (optional)
npm run dev                      # the Cognito app client must list http://localhost:<port>/auth/callback as a callback URL
npm run build                    # same variables at build time for the hosted bundle
```

The API's CORS must allow the dev origin (API.md lists `http://localhost:5178`), and the Cognito app client must be a
public client (no secret, PKCE) with `/auth/callback` as callback URL and the site origin as sign-out URL. Tokens live
in `sessionStorage` and are refreshed with the refresh token; "Sign out" clears them and ends the Cognito session.

## Verification scripts

- `node scripts/check-text-scorer.mjs <expected.json>` — text scorer and rules vs Python (expected file produced by a
  small Python script that imports `../artifacts/trust_rules.py`).
- Embedding / pHash / heads check: Python reference (torchvision + onnxruntime + PIL) vs the JS pipeline run in Node
  with `jpeg-js`; numbers above. Both scripts live in the session scratch folder and are not part of the app.

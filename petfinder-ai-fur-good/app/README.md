# PawTrust front-end (S5)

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
| `/` | Feed of the 12 demo appeals as appeal cards (trust chip on the cover, one aggregate progress bar, next unfunded item); blocked appeals are desaturated with a "Hidden from donors" ribbon. Filter by status; "how trust works" strip |
| `/new` | Create appeal in 3 steps (Animal & photos → Costs & clinic → Review). Photo tiles with the coach score as a ring gauge, species chip, duplicate banner and (remote) a server-analysis skeleton; items table with procedure autocomplete, RM prefix and live range hint; clinic select with the verification chip; review step with a live preview of the card. Trust panel beside the form |
| `/appeal/:id` | Two columns from 1024 px (content 7/12, sticky pay panel 5/12). Gallery 16:10 with thumbnails and a "coach pick" tag; story; trust panel (one row per rule, "Why these rules" disclosure). Pay panel: checkbox rows with inline amounts, funded items collapsed, segmented method control (Card · FPX · DuitNow · e-wallet, simulated chips), sponsor line, tip toggle, "Pay RM 160 by card". After paying (or back from Stripe) a receipt panel: amount earmarked to the clinic, lines, receipt hash with copy, ledger link, held notice |
| `/ledger` | Public ledger with search, type chips (donations, sponsor match, tips, payouts, held) and a CSV of the visible rows (download plus a copyable text box when the download is blocked). Table becomes stacked cards at 768 px. Payout rows link to their public receipt. Redacted per PDPA 2010 |
| `/sponsor` | Public page of the fictional sponsor: the matching rule, total matched, appeals matched, cap, per-appeal progress to the cap |
| `/clinic` | Clinic panel (auth + Cognito group `clinic` against the API; always open in the mock). Claim a clinic by registration ("Use the demo clinic" in demo mode), verify card with the registry hint, appeals table with raised / paid out / held / available and a "Pay out" confirm dialog, payout receipt sheet, payout history, empty states |
| `/payouts/:id` | Public payout receipt (lines, date, hash); linked from ledger payout rows |
| `/admin` | Alerts: review and blocked appeals with the rule that fired (`GET /admin/alerts` in remote mode, admin sign-in), "reset demo data" |
| `*` | 404 page; an error boundary keeps the header and footer when a page throws |

Design system: `DESIGN.md` is the brief; the tokens live in `src/styles.css` (`:root`) and the components in `src/components/ui/`
(Button, Badge/TrustChip, Progress + Ring, Money, Hash, Card, Field, Skeleton, EmptyState, Toast, Stepper, Dialog, Segmented).
Fonts: Fraunces (display), Inter Tight (UI), JetBrains Mono (ids, hashes, amounts) from Google Fonts with system fallbacks.
Works at 390 px and desktop: no horizontal scroll, tables stack below 768 px, 44-px controls, labels on every input, visible focus,
alt text on images, `prefers-reduced-motion` respected. The "Demo build" banner is one line and can be dismissed for the session.

## Languages (i18n)

The UI is bilingual: **English** (default) and **Bahasa Malaysia** (`ms`). The layer is `src/i18n/` with no dependency:

- `en.js` / `ms.js`: flat dictionaries, one key per string, grouped by page or component (`nav.*`, `home.*`, `appeal.*`,
  `create.*`, `clinic.*`, `ledger.*`, `sponsor.*`, `admin.*`, `rules.*` / `reasons.*` / `trust.*` for the trust rules, `chip.*`,
  `dialog.*`, `hash.*`, `progress.*`, `stepper.*` for the UI primitives). `{var}` is interpolated; `key.one` / `key.other` are
  picked by `vars.n`. A key missing in `ms.js` falls back to English. Both files hold the same keys (482).
- `core.js` (pure, no React): `translate`, `makeT`, `tEn`, language detection and Intl formatters (`moneyIn`, `numberIn`,
  `dateShortIn`, `dateTimeIn`, `agoIn`). The locale is `en-MY` or `ms-MY`; money stays `RM 1,355` in both languages.
- `index.js`: `I18nProvider` (mounted in `Layout.jsx`) and `useT()`, which returns `{ t, lang, setLang, money, number, ago,
  dateShort, dateTime }` bound to the active language. Components call `t('key', vars)` and the formatters from the hook.
- `components/LangSwitch.jsx`: the `EN · MS` radio group (44-px targets) in the nav and the footer.

The language is saved in `localStorage` (`pawtrust.lang`); without a saved value it follows `navigator.language` when it starts
with `ms`, else English. `<html lang>` follows the switch. The trust rule names, long explanations and the reasons listed on
`/admin` are translated: `trustStatus(scenario, signals, t)` and `RULE_META[rule].explain(signals, scenario, t)` take an
optional translator and default to English, so `scripts/check-text-scorer.mjs` and the Python parity are unchanged.

What stays in English: the 12 demo appeals (names, descriptions, item names, clinic and sponsor names, all data), the CSV
header and values, the `trust.rules[*].detail` strings the API stores (remote mode shows the server's own English detail),
error messages thrown by the API or by `src/lib/auth.js`, and product names (FPX, DuitNow, Stripe, PetFinder.my).

Malay register: formal Bahasa Malaysia. Fixed terms: rayuan (appeal), derma (donate), klinik yang disahkan (verified clinic),
lejar awam (public ledger), dihadkan (held / escrow), disahkan (verified), bayaran keluar (payout), padanan penaja (sponsor
match). Never "diperakui".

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
| **mock** (default) | `VITE_API_BASE` unset or empty | In-memory + localStorage (`pawtrust.db.v1`), seeded from `src/data/demoCampaigns.json`; trust computed in the browser with `evaluateCampaign()`. Implements the S5 routes too (clinic claim / verify / me / payouts, sponsor totals, admin alerts) on the fixtures, so the whole clinic flow is demoable offline | None (demo account-age slider; clinic and admin always visible) | All simulated |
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
- `/admin`: `GET /admin/alerts` and "Reset demo data" need an admin sign-in (group `admin`).
- `/clinic`: `GET /clinic/me` needs a signed-in user linked to a clinic (`POST /clinic/claim`); the nav shows "Clinic" / "Admin" when
  the ID token's `cognito:groups` claim carries the group. Demo mode in the front (`VITE_DEMO_MODE=true`, always on in the mock)
  shows the "Use the demo clinic" button (claims `VC/109/2026`) and the registry hint returned by the API (`registryHint`);
  `VITE_DEMO_REGISTRY` overrides the hint used by the mock.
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

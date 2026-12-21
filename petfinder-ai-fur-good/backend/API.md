# PawTrust API (S4 contract + S5 additions)

HTTP API (API Gateway v2) in front of one Python 3.12 Lambda. JSON in and out. All amounts are integer MYR.
Base URL comes from `VITE_API_BASE` in the front; when it is unset the front keeps the S3 mock (`app/src/api/index.js`).
The API stays on its own `execute-api` URL (it is not routed through CloudFront, which would create a circular
reference between the distribution and the Lambda environment). CORS: `https://<CloudFront domain>`,
`http://localhost:5178` and the optional `SiteOrigin` parameter.

Auth: Amazon Cognito user pool (email + password, hosted UI, PKCE, no client secret). Routes marked **auth** need the
ID token as `Authorization: Bearer <jwt>` (JWT authorizer on the HTTP API). Donors never sign in.
App client callback URLs: `http://localhost:5178/auth/callback`, `https://<CloudFront domain>/auth/callback` (+ `SiteOrigin`);
sign-out URLs: `http://localhost:5178`, `https://<CloudFront domain>` (+ `SiteOrigin`). Group `admin` for `/admin/*`; group `clinic` for
`/clinic/verify`, `/clinic/me`, `/clinic/payouts` outside DemoMode (see S5).

| Method | Path | Auth | Body | Returns |
|---|---|---|---|---|
| GET | `/clinics` | no | — | `[{id, name, city, state, verified, registration, fictional}]` |
| GET | `/sponsor` | no | — | `{id, name, matchRate, capPerCampaignMyr, note, fictional}` |
| GET | `/procedures` | no | — | `[{key, label, species, low, high, unit}]` |
| GET | `/campaigns` | no | — | `Campaign[]` newest first (max 200) |
| GET | `/campaigns/{id}` | no | — | `Campaign` or 404 |
| GET | `/ledger` | no | — | `LedgerEntry[]` newest first (redacted, max 500) |
| GET | `/me` | auth | — | `{alias, accountAgeDays, activeCampaigns}` |
| PATCH | `/me` | auth | `{accountAgeDays}` | same as GET; only when `DEMO_MODE=true` (demo slider), else 403 |
| POST | `/photos/upload-url` | auth | `{contentType, bytes}` | 201 `{photoId, uploadUrl, key}`; presigned S3 PUT, 5 min, ≤ 8 MB, image/jpeg·png·webp |
| POST | `/photos/analyze` | auth | `{photoId}` | `PhotoAnalysis` (server recomputes everything from the S3 object); 409 `not_uploaded` before the PUT, 413 `too_large`, 422 `not_an_image` |
| POST | `/campaigns` | auth | `CreateCampaign` | 201 `Campaign` (server recomputes signals and trust); 422 `new_account_limit` (see below) |
| POST | `/donations` | no | `Donation` | card + Stripe configured → `{checkoutUrl, sessionId}`; otherwise `{receiptHash, entries, simulated: true}` |
| GET | `/donations/{sessionId}` | no | — | `{status: 'pending'|'paid'|'expired', receiptHash, entries}` |
| POST | `/stripe/webhook` | Stripe signature | Stripe event | 200; writes ledger on `checkout.session.completed`; 503 when Stripe is not configured |
| POST | `/admin/reset` | auth, group `admin` | — | reseeds the 12 demo campaigns; `DEMO_MODE=true` only (403 otherwise) |
| GET | `/health` | no | — | `{ok: true}` |

Errors are `{error: <snake_case code>, detail?: string, ...}` with 400 (validation: `invalid_field`, `invalid_json`,
`unsupported_type`), 401 `unauthorized`, 403 `forbidden`/`demo_only`/`clinic_not_claimed`, 404 (`campaign_not_found`, `photo_not_found`,
`session_not_found`, `route_not_found`, `registration_unknown`, `payout_not_found`), 409 (`not_uploaded`, `photo_not_analyzed`,
`photo_already_used`, `campaign_closed`, `clinic_already_claimed`, `already_linked`, `clinic_unverified`, `campaign_blocked`,
`nothing_to_pay_out`), 413, 422 (`new_account_limit`, `not_an_image`, `registration_not_in_registry`), 503. 500 is `{error: 'internal_error'}` without details.

```
PhotoAnalysis = { photoId, url, width, height, coach, p_cat, species: 'cat'|'dog',
  duplicate: { matched, fused, cosine, hamming, source: null | { kind: 'dataset'|'campaign', ref, campaignId|null },
               nearest: { kind, ref, campaignId|null } } }      // nearest = closest photo even when not matched

CreateCampaign = { name, species: 'cat'|'dog', location, description,
  items: [{ name, procedure|null, amount_myr }], clinicId, photoIds: [photoId], cover: photoId }
  // 1-8 distinct photoIds owned by the caller, each already analysed and not yet in another campaign; cover ∈ photoIds;
  // 1-20 items, amount_myr ≥ 1; procedure must be a key of /procedures or null.

Campaign = { id, name, species, location, rescuerAlias, accountAgeDays, createdAt, description, descriptionSource,
  photos: [{ photoId, url, width, height, coach, p_cat, hamming, matched, cosine, fused, matchedCampaignId }], cover,
  items: [{ id, name, procedure|null, amount_myr, raised_myr }], clinicId, status: 'open'|'closed',
  trust: { status: 'verified'|'review'|'blocked', rules: { <rule>: { fired, detail|null } }, signals: { ... },
           payoutBlocked, limits: null | {max_active_campaigns, max_goal_myr}, reasons: [string] },
  scenarioId, demoVariant, demo }     // the last three are null/false for user campaigns, set for the 12 demo appeals
  // photos[].matched = ref of the matched photo (dataset file name or photoId) when the v4 rule fired, else null;
  // photos[].hamming = raw min Hamming to the nearest indexed hash (shown as-is; the rule is the fused score).

Donation = { campaignId, allocations: [{ itemId, amount_myr }], tipMyr, method: 'card'|'fpx'|'duitnow'|'ewallet', sponsorMatch,
  returnOrigin? }   // optional string, the browser's window.location.origin; see Payments (ignored unless on the allowed list)
LedgerEntry = { id, campaignId, itemId|null, kind: 'donation'|'sponsor_match'|'tip'|'payout', amount_myr, date, clinicId|null,
  receiptHash, method, simulated, held, releasedAt|null }   // held = clinic unverified at payment time (escrow); no donor or rescuer identity
  // releasedAt (S5) = when /clinic/verify flipped held to false; null for every entry that was never held
  // method is stored lowercase ('fpx', 'duitnow', 'ewallet', 'card'; 'sponsor' for matches). receiptHash is a 64-hex sha256.
```

`url` values are always absolute: `https://<CloudFront domain>/media/<key>` (env `MEDIA_BASE`).

## Server-side signals (the browser values are never trusted)
1. Image from S3 → EfficientNet-B0 fp32 ONNX (onnxruntime CPU; preprocessing identical to `app/src/lib/preprocess.js`:
   EXIF orientation applied, resize short side 256, centre crop 224, ImageNet mean/std) → 1280-d embedding.
2. Coach score and species from `artifacts/coach_ridge.json` and `artifacts/species_logreg.json` (same linear heads as the front).
3. Duplicate check, exactly the v4 operating point (`artifacts/dup_thresholds_v4.json`): query = full image only;
   PCA-128 (`pca128.npz`: `Z = (E - mean) @ components.T`, L2 unit, `int8 = clip(round(Z*127))`), cosine against every
   indexed vector (7 per dataset photo: full, c80, c60, tl, tr, bl, br) plus the live vectors of published campaigns
   (full, c80, c60 of each uploaded photo, `LIVE_INDEX_CROPS`); pHash 64-bit (DCT 32×32 ortho, top-left 8×8, threshold = median
   of the 63 AC terms) of the query and its mirror against the three hashes per photo (full, c80, c60) → min Hamming;
   `fused = cosine + 0.25 * max(0, 1 - min(ham,16)/16)`; `matched = fused > 0.98738`. Dataset rows map to
   `index_adoption.csv` + `index_pawpularity.csv` (v1 order).
   **The browser preview uses pHash ≤ 9 against the fixture index only, so a draft can preview as clean and publish as
   blocked (or the reverse).** The published status is the server's.
4. Text anomaly: `score_text_compact` from `artifacts/trust_rules.py` with `artifacts/text_anomaly_compact.json`.
5. Cost check: `cost_check` with `artifacts/vet_price_reference.json`. Clinic verified from the clinics seed.
6. Account: `USER#<sub>` created on first authenticated call (`createdAt`); `accountAgeDays` from it (overridable with
   PATCH /me in demo mode); alias = `rescuer-` + first 6 hex of sha256(sub). Active campaigns counted from the table.
7. `trust_status(scenario, signals)` from `trust_rules.py` decides `verified | review | blocked`. The reused-photo rule
   receives, per photo, `hamming = min(raw, 9)` when the v4 fused rule matched and `null` otherwise, so the rule fires
   exactly when `fused > threshold`. Blocked campaigns are stored, returned once to their creator by POST /campaigns,
   and then never listed or fetched publicly (404); their photos do not enter the live index. In `DEMO_MODE` the
   seeded demo appeals (`demo: true`) stay visible whatever their status, so the gallery shows every rule firing.
8. New-account limits (`account < 30 days`) are enforced: a second active campaign or a goal above RM 2,000 answers
   422 `{error: 'new_account_limit', limits}` before anything is written.

## Storage
DynamoDB single table `PK/SK`, on-demand: `CAMPAIGN#id / META`, `CAMPAIGN#id / ITEM#n` (both on `GSI1PK=CAMPAIGNS`,
`GSI1SK=createdAt#META|#ITEM#n`, so the public list is one query), `LEDGER / ENTRY#<ts>#<id>`, `PHOTO#photoId / META`
(owner sub, key, analysis, campaignId once published, int8 vectors base64 per crop, pHash hex per crop of the uploaded
image only; published photos also carry `GSI1PK=PHOTOS, GSI1SK=publishedAt#photoId`), `USER#sub / META`,
`USER#sub / CAMPAIGN#<createdAt>#<id>` (owner pointer for the active-campaign count), `SESSION#stripeSessionId / META`.
The live duplicate index = all `PHOTO#` items with `published=true`, loaded at cold start and refreshed when older than 60 s.
S3 bucket (private): `uploads/<sub>/<photoId>.<ext>` (presigned PUT), `uploads/demo/<file>` (seeded demo photos),
`index/` (v4 npz + phash csv + pca128.npz + index CSVs + `effb0_features.onnx`). Photos are served through the CloudFront
distribution at `/media/<key>` (origin access control; a CloudFront Function strips the `/media` prefix).

## Payments
Stripe Checkout, test mode, currency `myr`, one line item per allocation plus the tip; `metadata` carries
`campaignId`, `allocations` (JSON), `sponsorMatch`, `tipMyr`; the tip line item is named "Tip to PetFinder.my". The Checkout
session is created with `currency: 'myr'` (Adaptive Pricing must be off in the sandbox Dashboard for MYR to show first, see
README). Success URL `${origin}/appeal/{campaignId}?session={CHECKOUT_SESSION_ID}`, cancel URL `${origin}/appeal/{campaignId}`,
where `origin` is the request's `returnOrigin` **only if** it is one of: `SITE_URL` (the `SiteOrigin` parameter when set, else
the CloudFront domain), `http://localhost:5178`, `http://localhost:5179`; any other value, or no `returnOrigin`, falls back to
`SITE_URL`. The remote client sends `window.location.origin`.
`receiptHash = sha256(payment_intent id)`; simulated payments use `sha256('simulated:' + random)`; sponsor-match entries get
`sha256(receiptHash + ':match:' + itemId)`. Keys in SSM Parameter Store (`/pawtrust/stripe/secret`, `/pawtrust/stripe/webhook`);
when absent the server answers every method as simulated, flagged `simulated: true`, so the demo never breaks. Only
`method: 'card'` goes through Checkout; the other methods are always simulated. `GET /donations/{sessionId}` also asks
Stripe for a pending session and finalises it if it is already paid (webhook delays).
Sponsor match: same rule as the mock (50% of the donation, cap per campaign, only when the campaign is `verified`).
Escrow: if the clinic is unverified the donation and match entries are written with `held: true` (tips are never held).
Blocked or closed campaigns refuse donations with 409 `campaign_closed`.

## S5 additions (2026-12-21): clinic panel, payouts, sponsor, admin

Cognito group `clinic`. A clinic user is linked to one clinic through `POST /clinic/claim`.

| Method | Path | Auth | Body | Returns |
|---|---|---|---|---|
| POST | `/clinic/claim` | auth | `{registration}` | 200 `{clinic, verified}`; links the caller's sub to the clinic whose `registration` matches the seed (case and whitespace ignored); `verified` comes from the demo registry (`clinic_registry.json`, fictional numbers in the Malaysian Veterinary Council format); 404 `registration_unknown`. In DemoMode several subs may claim the same clinic and a sub may move to another clinic (it is unlinked from the previous one); outside DemoMode 409 `clinic_already_claimed` (clinic already linked to another sub) and 409 `already_linked` (caller already linked to another clinic, body carries `clinicId`). Repeating the same claim is always 200. |
| POST | `/clinic/verify` | auth, clinic | `{registration}` | re-checks the registry (any registry number, not only the clinic's own); on success sets `verified=true`, `verifiedAt` (kept if already set), `registration` = the registry number that passed, releases every `held` ledger entry of the clinic's appeals (`held=false`, `releasedAt`), re-evaluates the trust of the clinic's appeals whose `clinic_unverified` rule had fired (same rules as creation: pt-0010 goes `review` → `verified`, `payoutBlocked` false) and returns 200 `{clinic, released: n, reevaluated: m}`; 422 `registration_not_in_registry` otherwise (in DemoMode the error body also carries `hint`: a registry number that works). Idempotent. |
| GET | `/clinic/me` | auth, clinic | — | `{clinic, appeals: [{id, name, species, cover, coverUrl, createdAt, status, trust, goal_myr, raised_myr, paidOut_myr, held_myr, available_myr}], payouts: Payout[] (newest first), registryHint}`; appeals = every appeal of the clinic, newest first, blocked ones included; `available_myr = max(0, raised − paidOut − held)`; `registryHint` = a registry number not owned by any seed clinic when DemoMode, else null |
| POST | `/clinic/payouts` | auth, clinic | `{campaignId}` | **201** `Payout`; one line per item with `raised − paid_out − held > 0` (tips excluded, held excluded); 404 `campaign_not_found`, 403 `forbidden` (appeal of another clinic), 409 `clinic_unverified`, 409 `campaign_blocked` (trust `blocked`), 409 `nothing_to_pay_out` |
| GET | `/payouts/{id}` | no | — | `Payout` (public receipt: no identities); 404 `payout_not_found` |
| GET | `/sponsor` | no | — | now also `{matchedTotal_myr, appealsMatched, capPerCampaignMyr, matches: [{campaignId, name, matched_myr, cap_myr}]}`; totals from the ledger (`sponsor_match` entries, held ones included), `matches` sorted by `matched_myr` desc, `cap_myr` = `capPerCampaignMyr` |
| GET | `/admin/alerts` | auth, admin | — | `[{id, name, species, location, rescuerAlias, accountAgeDays, createdAt, status, clinicId, cover, coverUrl, demo, goal_myr, raised_myr, trust}]` for `review` and `blocked` appeals (user-created blocked appeals too, which the public routes never show), newest first; 403 `forbidden` without the group |

Clinic-route access (`auth, clinic`): the caller must be linked to a clinic (403 `clinic_not_claimed` otherwise) and, outside
DemoMode, belong to the Cognito group `clinic` (403 `forbidden`). In DemoMode the group is not required: claiming is enough,
so a judge becomes a clinic by signing in and calling `POST /clinic/claim` with a seed registration (`GET /clinics` lists them).

```
Payout = { id, campaignId, clinicId, amount_myr, lines: [{itemId, name, amount_myr}], date, receiptHash, simulated: true }
  // receiptHash = sha256(id + ':' + JSON.stringify(lines) with sorted keys and no spaces); id = 'po-' + 8 hex
LedgerEntry.kind adds 'payout' (amount_myr positive, itemId null, clinicId set, method 'payout', held false, simulated true);
  the payout ledger entry's `id` IS the payout id and its receiptHash is the payout's, so GET /payouts/{entry.id} is the receipt.
Campaign.items[] adds paid_out_myr (0 until the first payout). Clinic = { id, name, city, state, verified, verifiedAt|null, registration, fictional }
  (GET /clinics, clinic in /clinic/* responses; the stored `cognitoSubs` never leave the server).
```
`GET /clinics` returns the live `verified`/`verifiedAt`/`registration` of the stored `CLINIC#` rows (seed values until the seed
or a claim writes them). The live flag also drives `held` on new donations and the `clinic_unverified` rule of new appeals.
`POST /admin/reset` rewrites the 12 `CLINIC#` rows (fixture flags, no claims) and deletes every payout, so a judge has to
claim again after a reset.
Ledger entries written while the clinic was unverified carry `held: true`; `/clinic/verify` flips them. The public
ledger shows `held` as a chip. Storage: `CLINIC#id / META` (adds `cognitoSubs: []`, `verified`, `verifiedAt`),
`CLINIC#id / PAYOUT#<ts>#<id>` (GSI1 `PAYOUTS` / `<ts>#<id>`), `PAYOUT#<id> / META` (pointer `{clinicId, payoutSK}` so the
public receipt is two gets), `USER#sub / META` gains `clinicId` (pointer confirmed against `cognitoSubs`). `CLINIC#` META rows
are also on GSI1 `CLINICS` (one query for `GET /clinics`) and keep `seedRegistration` and `verifiedRegistration` next to the live
`registration`. `clinic_registry.json` lives in `src/artifacts/` and is copied by
`sync_artifacts.sh` from `../artifacts/`; it lists the registration numbers of the seed clinics marked verified plus
a few extra fictional entries; unverified seed clinics have numbers that are NOT in the registry (so the demo can
show the verify flow failing, then succeeding with a registry number shown on the page in DemoMode).

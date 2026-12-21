# PawTrust API (S4 contract)

HTTP API (API Gateway v2) in front of one Python 3.12 Lambda. JSON in and out. All amounts are integer MYR.
Base URL comes from `VITE_API_BASE` in the front; when it is unset the front keeps the S3 mock (`app/src/api/index.js`).
The API stays on its own `execute-api` URL (it is not routed through CloudFront, which would create a circular
reference between the distribution and the Lambda environment). CORS: `https://<CloudFront domain>`,
`http://localhost:5178` and the optional `SiteOrigin` parameter.

Auth: Amazon Cognito user pool (email + password, hosted UI, PKCE, no client secret). Routes marked **auth** need the
ID token as `Authorization: Bearer <jwt>` (JWT authorizer on the HTTP API). Donors never sign in.
App client callback URLs: `http://localhost:5178/auth/callback`, `https://<CloudFront domain>/auth/callback` (+ `SiteOrigin`);
sign-out URLs: `http://localhost:5178`, `https://<CloudFront domain>` (+ `SiteOrigin`). Group `admin` for `/admin/*`.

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
`unsupported_type`), 401 `unauthorized`, 403 `forbidden`/`demo_only`, 404 (`campaign_not_found`, `photo_not_found`,
`session_not_found`, `route_not_found`), 409 (`not_uploaded`, `photo_not_analyzed`, `photo_already_used`, `campaign_closed`),
413, 422, 503. 500 is `{error: 'internal_error'}` without details.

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

Donation = { campaignId, allocations: [{ itemId, amount_myr }], tipMyr, method: 'card'|'fpx'|'duitnow'|'ewallet', sponsorMatch }
LedgerEntry = { id, campaignId, itemId|null, kind: 'donation'|'sponsor_match'|'tip', amount_myr, date, clinicId|null,
  receiptHash, method, simulated, held }   // held = clinic unverified at payment time (escrow); no donor or rescuer identity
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
`campaignId`, `allocations` (JSON), `sponsorMatch`, `tipMyr`. Success URL `${SiteOrigin}/appeal/{campaignId}?session={CHECKOUT_SESSION_ID}`,
cancel URL `${SiteOrigin}/appeal/{campaignId}` (`SiteOrigin` = the parameter when set, else the CloudFront domain).
`receiptHash = sha256(payment_intent id)`; simulated payments use `sha256('simulated:' + random)`; sponsor-match entries get
`sha256(receiptHash + ':match:' + itemId)`. Keys in SSM Parameter Store (`/pawtrust/stripe/secret`, `/pawtrust/stripe/webhook`);
when absent the server answers every method as simulated, flagged `simulated: true`, so the demo never breaks. Only
`method: 'card'` goes through Checkout; the other methods are always simulated. `GET /donations/{sessionId}` also asks
Stripe for a pending session and finalises it if it is already paid (webhook delays).
Sponsor match: same rule as the mock (50% of the donation, cap per campaign, only when the campaign is `verified`).
Escrow: if the clinic is unverified the donation and match entries are written with `held: true` (tips are never held).
Blocked or closed campaigns refuse donations with 409 `campaign_closed`.

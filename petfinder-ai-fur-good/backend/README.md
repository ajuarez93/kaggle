# PawTrust backend (S5)

One Python 3.12 Lambda (arm64, 1024 MB, 30 s) behind an HTTP API, Cognito for rescuers, clinics and admins, DynamoDB single table, a
private S3 bucket for uploads and the duplicate index, CloudFront for the static front (`/`) and the photos (`/media/*`),
Stripe Checkout in test mode. The contract is [API.md](API.md) (shared with the front).

```
backend/
  template.yaml        SAM template (all resources, parameters, outputs)
  Makefile             `BuildMethod: makefile`: manylinux arm64 wheels via pip, no Docker
  requirements.txt     numpy, pillow, onnxruntime, stripe (boto3 comes with the runtime)
  sync_artifacts.sh    copies trust_rules.py + the JSON heads/seeds into src/ (generated copies)
  src/
    app.py             router (API Gateway v2 events -> modules), error envelope
    auth.py            Cognito claims, USER# item, alias, account age
    photos.py          presigned upload, analyze, photo views
    campaigns.py       clinics (seed + live CLINIC# rows), sponsor (+ match totals), procedures, campaigns, /me, /admin/reset, /admin/alerts
    clinics.py         S5 clinic panel: /clinic/claim, /clinic/verify (registry check, escrow release), /clinic/me, /clinic/payouts, /payouts/{id}
    donations.py       sponsor-match/tip maths (same as the mock), ledger, Stripe Checkout + webhook
    signals.py         ONNX embedding, heads, pHash, text/cost signals, trust evaluation
    dupindex.py        dataset index (npz + csv from S3 `index/`) + live index (published PHOTO# items)
    store.py           DynamoDB/S3 access + in-memory stubs (PAWTRUST_STORE=memory)
    demo.py            seed of the 12 clinics (CLINIC# rows) and the 12 demo appeals (also behind POST /admin/reset)
    trust_rules.py     GENERATED copy of ../artifacts/trust_rules.py
    artifacts/         GENERATED copies: coach_ridge, species_logreg, text_anomaly_compact, vet_price_reference,
                       dup_thresholds_v4, clinic_registry (fictional veterinary registry), demo_seed (= app/src/data/demoCampaigns.json)
  scripts/
    upload_index.sh    copies the index bundle + ONNX model to s3://<UploadsBucket>/index/
    seed_demo.py       writes the 12 clinics, the 12 demo campaigns, photos and ledger (DynamoDB + S3, or --memory)
  tests/               pytest, offline (in-memory store); pipeline parity against the real index files
```

The files marked GENERATED are committed so tests and `sam build` work from a clean checkout; after editing the
originals (`../artifacts/*`, `../app/src/data/demoCampaigns.json`) run `./sync_artifacts.sh` again.

## Build

```bash
cd backend
./sync_artifacts.sh          # refresh the generated copies (only after changing the originals)
sam validate --lint
sam build                    # Makefile: pip downloads manylinux_2_28 aarch64 wheels for cp312, copies src/, trims tests
du -sh .aws-sam/build/ApiFunction   # measured 2026-12-21: 138 MB unzipped (limit 250 MB)
```

No Docker is needed: the Makefile asks pip for Linux arm64 wheels (`--platform manylinux_2_28_aarch64 ... --only-binary=:all:
--python-version 3.12`). Any local `python3` with pip works (3.9 or 3.12). The build was import-checked on the
`public.ecr.aws/lambda/python:3.12` arm64 image (see the test section). If you prefer the container build,
`sam build --use-container` also works and gives the same result.

## Tests

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest tests -q -rs
```

Everything runs offline against the in-memory store (no moto, no AWS). The pipeline parity tests
(`tests/test_pipeline.py`) need the real index files (Kaggle kernel outputs, not committed); `tests/conftest.py` reads
them from `PAWTRUST_V4_DIR` (`index_vectors_multicrop_int8.npz`, `index_phash_multicrop.csv`) and `PAWTRUST_V1_DIR`
(`pca128.npz`, `index_adoption.csv`, `index_pawpularity.csv`, `effb0_features.onnx`), defaulting to `backend/.index/v4-out`
and `backend/.index/v1-out` (gitignored; symlinks to the downloaded kernel outputs work), and skips with a message when
they are missing or `onnxruntime` is not installed.

Results on 2026-12-21 (Apple Silicon Mac, Python 3.12, onnxruntime 1.32 CPU, 29 tests, 2 s; `tests/test_clinic.py` covers the S5
routes: claim, verify + escrow release, /clinic/me totals, payout maths and idempotency, public receipt, sponsor stats, admin alerts):

| Check | cosine | Hamming | fused | Result |
|---|---|---|---|---|
| `21f4a6abf-1.jpg` vs its own index row | 0.9976 | 0 | 1.2476 | matched (dataset) |
| `dde9d290a-2.jpg` vs its own index row | 0.9941 | 0 | 1.2441 | matched (dataset) |
| `c32ecd5bf-3.jpg` vs its own index row | 0.9983 | 0 | 1.2483 | matched (dataset) |
| 60 % centre crop of `dde9d290a-2.jpg`, JPEG q40 | 0.8824 | 0 | 1.1324 | matched (v4 recall 0.998) |
| uniform noise 640×480 | 0.9043 | 14 | 0.9355 | not matched (threshold 0.9874) |
| horizontal gradient 640×480 | 0.9312 | 14 | 0.9624 | not matched |
| same bytes re-uploaded after publishing (live index) | 1.0000 | 0 | 1.2500 | matched (campaign) |

Coach and species on the three demo photos equal the fixture values (24.63 / 33.44 / 49.70; p_cat 1e-5 / 0.99999 / 0.01059).
`analyze` (3 ONNX runs for full + c80 + c60, PCA, pHash ×2, search over 477,561 vectors and 204,669 hashes) takes
**78 ms median on this Mac** after warm-up; the index loads in 0.66 s and the ONNX session in 0.03 s from local disk.

The built package was also exercised on the `public.ecr.aws/lambda/python:3.12` **arm64** image with Docker on the same
Mac (`docker run --platform linux/arm64 ... -v .aws-sam/build/ApiFunction:/var/task`): imports, routes and the demo seed
work; with the real index mounted, cold load (index + ONNX session) 1.7 s, warm `analyze` 0.32–0.74 s with 2 CPUs and
**2.1–2.5 s when throttled to 0.6 CPU** (`--cpus=0.6`, about the CPU share of a 1024 MB Lambda). These are container
numbers on a laptop, not Lambda measurements (nothing was deployed). If 2 s per analysis is too slow for the UX, set
`LiveIndexCrops=full` (one ONNX run, about a third of the time; the live index then only covers the full image) or
raise `MemorySize` to 1769 MB (one full vCPU, same GB-s cost per analysis).

## Deploy (order matters)

Deployed on 2026-12-21 to account `kaggle` (us-east-1), stack `pawtrust`: site https://d2d248a194qqsw.cloudfront.net, API
`https://jw85zfoas3.execute-api.us-east-1.amazonaws.com/v1`, Cognito domain `pawtrust-ajuarez93`. Stripe test keys loaded in SSM on 2026-12-21 (sandbox "PawTrust demo",
webhook `pawtrust-api-checkout` on `checkout.session.completed`): card pays through Checkout test mode, the other
methods stay simulated.

1. **Deploy the stack**
   ```bash
   sam deploy --guided --stack-name pawtrust \
     --parameter-overrides StageName=v1 DemoMode=true SiteOrigin="" StripeSecretParam="" StripeWebhookParam="" \
     --capabilities CAPABILITY_IAM --resolve-s3
   ```
   Parameters: `StageName` (API stage, default `v1`), `DemoMode` (`true` enables PATCH /me, /admin/reset and the
   visibility of blocked demo appeals), `SiteOrigin` (optional extra origin for CORS, Cognito and the Stripe return URL;
   the CloudFront domain and `http://localhost:5178` are always included), `StripeSecretParam` / `StripeWebhookParam`
   (SSM parameter names; empty = payments simulated), `CognitoDomainPrefix` (default `pawtrust-<account id>`),
   `LiveIndexCrops` (default `full,c80,c60`). Note the outputs: `ApiUrl`, `CloudFrontDomain`, `SiteBucket`,
   `UploadsBucket`, `UserPoolId`, `UserPoolClientId`, `CognitoDomain`.
2. **Upload the index bundle** (about 60 MB + 16 MB model):
   ```bash
   scripts/upload_index.sh <UploadsBucket> <v4-out dir> <v1-out dir> [aws-profile]
   ```
   The Lambda downloads `index/*` to `/tmp` on its first invocation (cold start of a few seconds); until the files are
   there, `POST /photos/analyze` fails with 500 and every other route works.
3. **Seed the demo** (12 clinics as `CLINIC#` rows with the fixture `verified` flags and `paid_out_myr` 0 everywhere, 12 campaigns,
   28 photo items, 37 ledger entries, photo files to `uploads/demo/`):
   ```bash
   TABLE_NAME=<TableName> UPLOADS_BUCKET=<UploadsBucket> AWS_PROFILE=... python3 scripts/seed_demo.py --photos-dir ../app/public/demo
   ```
   Later resets: `POST /admin/reset` with an `admin`-group user (table only; the photo files stay). A reset rewrites the clinic
   rows too (claims and payouts are gone), so clinic accounts claim again afterwards.
4. **Create users**: Cognito console or `aws cognito-idp admin-create-user`; add the demo admin to the `admin` group
   (`GET /admin/alerts`, `POST /admin/reset`). Clinic accounts: with `DemoMode=true` nothing to do in Cognito, see below;
   with `DemoMode=false` add them to the `clinic` group as well.
5. **Build the front** with the outputs and publish it:
   ```bash
   cd ../app
   VITE_API_BASE=<ApiUrl> VITE_COGNITO_DOMAIN=<CognitoDomain> VITE_COGNITO_CLIENT_ID=<UserPoolClientId> \
   VITE_COGNITO_REDIRECT=https://<CloudFrontDomain>/auth/callback npm run build
   aws s3 sync dist/ s3://<SiteBucket>/ --delete
   aws cloudfront create-invalidation --distribution-id <id> --paths "/*"
   ```
   (Names match `app/.env.example`; the values come from the stack outputs. `VITE_MEDIA_BASE` is not needed: photo URLs are absolute.)
6. **Stripe (optional)**: put the test keys in SSM (`aws ssm put-parameter --name /pawtrust/stripe/secret --type SecureString ...`,
   same for `/pawtrust/stripe/webhook`), redeploy with `StripeSecretParam=/pawtrust/stripe/secret
   StripeWebhookParam=/pawtrust/stripe/webhook`, and register `<ApiUrl>/stripe/webhook` for `checkout.session.completed`
   and `checkout.session.expired` in the Stripe dashboard. Without this, every payment is simulated and flagged.
   Checkout sessions are created in `myr` (session `currency` and every line item). For MYR to be shown first on the Checkout
   page, turn **Adaptive Pricing off** in the sandbox: Dashboard → Settings → Payments → Checkout and Payment Links →
   Adaptive Pricing. That is a Dashboard setting the account owner flips; the code never changes it. The return URLs use
   the request's `returnOrigin` when it is `SITE_URL`, `http://localhost:5178` or `http://localhost:5179` (see API.md).

## Clinic panel (S5)

A clinic account is any Cognito user linked to a clinic. The link is made by `POST /clinic/claim {registration}` with the
registration of a seed clinic (`GET /clinics` lists the 12 with their `VC/<n>/2026` numbers). `verified` comes from
`src/artifacts/clinic_registry.json`: a fictional registry in the Malaysian Veterinary Council style that lists the 8 seed
clinics marked verified (VC/100-107/2026) plus 5 extra numbers (VC/120-124/2026); the 4 unverified seed clinics
(VC/108-111/2026) are absent on purpose.

**How a judge becomes a clinic in DemoMode**: sign in with any account (self sign-up through the hosted UI works), open the
clinic panel and claim e.g. `VC/109/2026` (Klinik Haiwan Subang Mewah, unverified; appeal pt-0010 is in `review` with its
donations `held`). `POST /clinic/verify` with the clinic's own number answers 422 `registration_not_in_registry` and, in
DemoMode, a `hint` with a number that works (`GET /clinic/me` also returns it as `registryHint`); verifying with that number
flips the clinic to verified, releases the held entries (`held=false`, `releasedAt`) and re-evaluates pt-0010 to `verified`.
`POST /clinic/payouts {campaignId}` then pays out `raised − paid_out` per item (tips never, held never), writes a public
`payout` ledger entry and a receipt at `GET /payouts/{id}`. Several judges may claim the same clinic in DemoMode and the
Cognito group `clinic` is not required. Outside DemoMode a clinic can be claimed by one account only, an account can be
linked to one clinic, and `/clinic/verify`, `/clinic/me` and `/clinic/payouts` need the `clinic` group (template `ClinicGroup`).

Payments stay simulated: a payout is a ledger movement plus a receipt hash (`sha256(payoutId + ':' + lines)`), no money moves.

## Environment variables (set by the template)

| Variable | Meaning |
|---|---|
| `TABLE_NAME`, `UPLOADS_BUCKET` | DynamoDB table and private bucket |
| `INDEX_PREFIX` | S3 prefix of the index bundle (`index/`) |
| `DEMO_MODE` | `true`/`false` (also: clinic routes without the `clinic` group, several accounts per clinic, `registryHint`) |
| `MEDIA_BASE` | `https://<CloudFront domain>/media`; every photo `url` is `MEDIA_BASE/<key>` |
| `SITE_URL` | front origin used for the Stripe success/cancel URLs (`SiteOrigin` or the CloudFront domain); also the default when `returnOrigin` is not on the allowed list |
| `STRIPE_SECRET_PARAM`, `STRIPE_WEBHOOK_PARAM` | SSM parameter names (empty = simulated) |
| `LIVE_INDEX_CROPS` | crops embedded per uploaded photo for the live index (`full,c80,c60`) |
| `ORT_THREADS` | onnxruntime intra-op threads (2) |
| Local only: `PAWTRUST_STORE=memory`, `INDEX_LOCAL_DIR`, `STRIPE_SECRET_KEY`/`STRIPE_WEBHOOK_SECRET`, `LIVE_REFRESH_S` | in-memory store, local index dir, direct Stripe keys, live-index refresh period |

The front talks to `ApiUrl` directly (`execute-api`), not through CloudFront: routing `/api` through the distribution
would make the distribution depend on the API while the Lambda environment (`MEDIA_BASE`, Cognito callback URLs, CORS)
depends on the distribution domain.

## Cost for 1,000 monthly users (list prices, not measurements)

Public AWS list prices (us-east-1, on-demand, as published at the time of writing; verify before quoting) and these
assumptions: 1,000 monthly users, 20 page views each (20,000 views, ~1.5 MB of assets and photos per view = 30 GB from
CloudFront), 25 API calls per user (25,000 Lambda invocations), 150 rescuers uploading 3 photos each (450 analyses),
0.5 GB stored photos, index bundle 80 MB, 40 DynamoDB rows read per API call.

| Service | List price | Monthly usage | Cost |
|---|---|---|---|
| CloudFront | always-free tier: 1 TB transfer + 10 M requests/month; beyond: $0.085/GB (US/EU), $0.0100 per 10k HTTPS requests | 30 GB, 60 k requests | $0.00 |
| S3 Standard | $0.023/GB-month; PUT $0.005/1k; GET $0.0004/1k | 0.6 GB, 1 k PUT, 60 k GET (CloudFront fills) | $0.04 |
| Lambda arm64 | $0.0000133334 per GB-s + $0.20 per 1 M requests; free tier 400 k GB-s + 1 M requests/month | 25 k requests; 24.5 k light calls × 0.1 s + 450 analyses × 2.5 s (the 0.6-CPU container number above, not a Lambda measurement) + 50 cold starts × 6 s = 3,875 s × 1 GB = 3,875 GB-s | $0.00 (free tier); $0.06 without it |
| API Gateway HTTP API | $1.00 per 1 M requests (first 300 M); 12-month free tier 1 M/month | 25 k requests | $0.03 |
| DynamoDB on-demand | $0.625 per 1 M write units, $0.125 per 1 M read units (prices after the Nov 2024 cut), storage $0.25/GB-month after 25 GB free | 1 M reads (25 k calls × 40 rows), 20 k writes, < 25 GB | $0.14 |
| Cognito | Lite tier: first 10,000 MAU free | 150 MAU | $0.00 |
| SSM Parameter Store | standard parameters: free | 2 | $0.00 |
| CloudWatch Logs | $0.50/GB ingested, first 5 GB free | < 1 GB | $0.00 |
| Stripe | test mode | — | $0.00 |
| **Total** | | | **about $0.20 per month** (about $0.30 once the 12-month API Gateway free tier ends) |

The analyze-step duration is the one number that matters for Lambda cost and it comes from a throttled container on a
laptop, **not from Lambda** (78 ms native on this Mac, 2.1–2.5 s in the 0.6-CPU arm64 container). Even at 5 s per
analysis the Lambda line stays under $0.10. The target from the project README (< 2 USD per 1,000 monthly users) holds
with a wide margin.

## Local run

```bash
PAWTRUST_STORE=memory DEMO_MODE=true INDEX_LOCAL_DIR=<dir with the six index files> \
python3 -c "import sys; sys.path.insert(0,'src'); import demo, app; demo.reseed(); print(app.handler({'routeKey':'GET /campaigns'})['statusCode'])"
```

`sam local start-api` also works with `--env-vars` setting `PAWTRUST_STORE=memory` (it needs Docker).

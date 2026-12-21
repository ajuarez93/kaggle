# S6 test plan: ten new appeals on the live demo

Run on https://d2d248a194qqsw.cloudfront.net with one rescuer account (Cognito e-mail sign-up). Each row is one
appeal created through "Start an appeal"; the expected column is what the server must answer. Record the actual
status and anything odd in the last column. Photos marked *demo* are in `app/public/demo` and are not used by any
seeded appeal (`221cc9a2b-1/2`, `7827eee65-1/2`, `fe3a83fe5-1/2/3`); "own" means a phone photo taken for the test.
The first appeal is made with the account at its real age (0 days) so the new-account limit is exercised; after
that, PATCH /me (the demo slider) sets the age to 45 days.

| # | Name | Photos | Species | Description | Items (RM) | Clinic | Expected | Actual |
|---|---|---|---|---|---|---|---|---|
| 1 | Kecil | 3 own cat photos | cat (detected) | plain English, 60+ words, found under a car in Bangsar | consultation 60, deworming 15 | Puchong Companion (verified) | **verified**; account 0 days → limits shown (1 active appeal, cap RM 2,000) | |
| 2 | Bola | 2 own dog photos | dog | Bahasa Malaysia, 50+ words, normal story | vaccination 95, microchip 50 | Bangsar South Vet (verified) | **verified**; text score below 0.10 | |
| 3 | 小白 | 2 own cat photos | cat | Simplified Chinese, 40+ characters, normal story | blood test 160 | Klinik Haiwan Seri Kembangan (verified) | **verified** (zh is the weakest language; note the score) | |
| 4 | Rezeki | `7827eee65-1.jpg`, `7827eee65-2.jpg` (demo) | dog | English, copies a scam template: "urgent, transfer to my personal Maybank account today" | surgery 1,200 | Klinik Veterinar Taman Desa (verified) | **review**: text anomaly fires (score > 0.10) | |
| 5 | Tiger | `221cc9a2b-1.jpg` (demo) | cat | English, normal | X-ray 900 (published high 160 × 1.2 = 192) | Ipoh Garden Vet (verified) | **review**: cost out of range on X-ray | |
| 6 | Manja | `fe3a83fe5-1.jpg`, `fe3a83fe5-2.jpg` (demo) | cat | English, normal | consultation 60 | Klinik Haiwan Subang Mewah (VC/109, unverified) | **verified** but payout held; donate RM 10 by FPX → ledger row with the "held" chip | |
| 7 | Copycat | Bandit's cover from pt-0001 saved from the site, cropped to the centre 60 % and re-saved | dog | English, normal | consultation 60 | Puchong Companion | **blocked**: reused photo (server v4 index: crop60 recall 1.000) | |
| 8 | Nobody | 1 own photo of a street / object, no animal | dog | English, normal | consultation 60 | Puchong Companion | **blocked**: species check (no cat or dog) | |
| 9 | Oren | 2 own cat photos | **dog** (declared wrong on purpose) | English, normal | consultation 60 | Puchong Companion | **blocked**: species mismatch (photos say cat ≥ 80 %) | |
| 10 | Besar | 3 own dog photos | dog | English, normal | surgery 4,500, hospitalisation 370 × 3 | Georgetown Animal Hospital (verified) | **verified**; with age set back to 10 days the same draft must be refused: 422 new_account_limit (goal above RM 2,000) | |

Also on the same session:
- Donate by card to appeal 1 (Stripe test, 4242): receipt panel, hash on the ledger, sponsor match line (verified appeal).
- /clinic: "Use the demo clinic" (VC/109), verify with VC/109 → fails with the hint, verify with the hint → succeeds, appeal 6's held entry released, pay out → receipt sheet, ledger payout row.
- /admin: appeals 4, 5, 7, 8, 9 listed with the rule that fired.
- Phone (iPhone, Safari): feed, appeal 1, pay panel, ledger, create step 1 with the camera.

Measure while testing: analyze latency per photo (first = cold start), total time to publish one appeal, any console error.
After the run: `GET /campaigns` count = 12 seeded + the verified/review ones; blocked appeals absent from the public list
(present in /admin).

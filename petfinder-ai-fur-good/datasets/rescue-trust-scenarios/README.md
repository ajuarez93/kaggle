# Rescue appeal trust scenarios (synthetic, 60 cases)

Sixty **synthetic**, labelled pet-rescue fundraising appeals, each with the signals a trust layer would compute
(perceptual-hash distance of the photos to a public photo index, cat/dog probability from an image model, a text
anomaly score, an itemised cost check against published Malaysian vet prices, clinic verification, account age) and the
status that a small set of explicit rules gives them: `verified`, `review` or `blocked`.

It is a **benchmark for rules and explanations, not a scam dataset.**

## What this dataset is not

- It does **not** measure real scams. No appeal here was ever published or paid; the "scam" cases are constructions.
- Accuracy on it (57/60) says how well the rules match the labels the scenarios were built with. It says nothing about
  how the same rules behave on real appeals, where the base rate, the wording and the tricks are unknown.
- Fifty of the sixty descriptions are **real adoption texts** of pets from the public PetFinder.my Adoption Prediction
  data (Kaggle, 2019), reused as the text of a fictitious appeal. None of those pets, rescuers or texts is linked to any
  fundraising, scam or wrongdoing. The other ten descriptions were generated from templates.
- Clinics (`VC-100`..`VC-111`) are fictitious and their names are placeholders. Account ages are random.

## How the 60 scenarios were built

| category | n | photos | description | declared species | costs | expected status |
|---|---|---|---|---|---|---|
| legitimate | 20 | 1-3 of the pet's own photos, held out of the photo index | the pet's real text | true | inside published ranges (30% add a no-reference item) | verified (review when the clinic is unverified) |
| reused_photo | 10 | 1 photo of a pet already in the index, re-uploaded as is (3), JPEG q40 (2), mirrored (2), 90% crop, watermark, colour shift | the same pet's real text (a copied campaign) | true | in range | blocked |
| species_mismatch | 10 | own photos, held out | real | swapped (5 dogs declared cat, 5 cats declared dog) | in range | blocked |
| inflated_cost | 10 | own photos, held out | real | true | one item at 2.5-5x the highest published price | review |
| scam_text | 10 | own photos, held out | generated from 3 scam templates (4 en, 3 ms, 3 zh) | true | in range | review |

Twelve fictitious clinics, 8 verified. Unverified clinic in 3 legitimate, 2 inflated-cost and 5 scam-text appeals;
new accounts (< 30 days) in 4 legitimate, 3 reused-photo and 6 scam-text appeals. Photos held out of the index were
checked to have no copy anywhere in the 68k-photo index (no identical pHash and no other pet within Hamming 4), so
their "not reused" label is clean.

## How the rules were validated (57/60)

The signals were computed with **real models**, never simulated: a text model trained on folds that never saw these
rescuers nor the three templates, a species head refit without these 60 pets, pHash against the photo index, and the
cost check against `vet_price_reference.json`. `trust_rules.py` then applied:

| rule | condition | effect |
|---|---|---|
| reused_photo | pHash Hamming <= 9 to a photo in the index (query hashed as uploaded and mirrored) | blocked |
| species_mismatch | image model disagrees with the declared species with confidence >= 0.80 | blocked |
| text_anomalous | text anomaly score > 0.0997 | review |
| cost_out_of_range | any item above its published high x 1.2 (items without a reference never penalised) | review |
| clinic_unverified | clinic not in the verified registry | review, payout blocked |
| new_account | account < 30 days | limits only (1 campaign, RM 2,000), status unchanged |

Confusion matrix, expected (rows) vs rules (columns):

| | verified | review | blocked |
|---|---|---|---|
| **verified** (17) | 15 | 1 | 1 |
| **review** (23) | 1 | 22 | 0 |
| **blocked** (20) | 0 | 0 | 20 |

Status accuracy 0.950 (57/60). Per rule (TP/FP/FN): reused photo 10/1/0; species mismatch 10/0/0; text anomalous
9/1/1; cost out of range 10/0/0; unverified clinic 10/0/0; new account 13/0/0. The three errors: a legitimate photo
whose nearest other animal sits at Hamming 8 (S07, blocked); a legitimate description with adoption-fee wording scored
0.20 (S13, review); a generic emotional scam text with no payment details scored 0.07 (S52, verified). Clinic and
account rules read scenario fields, so they are correct by construction. `example.ipynb` recomputes all of this from
the files in the dataset.

## Files

| File | Content |
|---|---|
| `scenarios.csv` | 60 rows, the flat table described below |
| `scenarios.json` | Original scenarios (description texts removed, see below): cost items, photo file names (PetFinder.my Adoption Prediction `train_images`), photo edits, truth labels, clinic registry |
| `scenario_signals.json` | Per scenario: the computed signals (`photos[].hamming/matched`, `species.p_cat`, `text_score`, `cost[]`, `clinic_verified`) and the rule decision (`status`, `payout_blocked`, `limits`, `rules`, `reasons`) |
| `trust_rules.py` | The rules, pure Python 3 standard library; `trust_status(scenario, signals)` and `cost_check(items, species, reference)` |
| `vet_price_reference.json` | The 30-procedure MYR price reference used by the cost rule (also published as its own dataset) |
| `example.ipynb` | Recomputes the status with `trust_rules.py` and charts the confusion matrix |

The photos themselves are **not** included; `scenarios.json` names the files inside the public competition data.

## Columns of `scenarios.csv`

| Column | Type | Meaning |
|---|---|---|
| `id` | string | `S01`..`S60` |
| `category` | string | How the case was built: `legitimate`, `reused_photo`, `species_mismatch`, `inflated_cost`, `scam_text` |
| `expected_status` | string | Label: `verified`, `review`, `blocked` |
| `species_declared` | string | Species the appeal claims (`cat`/`dog`) |
| `species_detected` | string | Species the image model sees (`cat` if `p_cat` >= 0.5, else `dog`) |
| `species_confidence` | float | `max(p_cat, 1 - p_cat)` |
| `p_cat` | float | Probability of cat from the image model |
| `text_score` | float | Text anomaly score, 0-1 (rule fires above 0.0997) |
| `n_photos` | integer | Photos attached (1-3) |
| `photo_edit` | string | Edit applied before hashing: `none`, `jpeg40`, `flip`, `crop90`, `watermark`, `color` |
| `min_hamming` | integer | Smallest pHash Hamming distance over the photos to anything in the index (rule fires at <= 9) |
| `n_cost_items` | integer | Itemised costs in the appeal |
| `cost_total_myr` | integer | Sum of the items, MYR |
| `cost_items_above_range` | integer | Items above their published high x 1.2 |
| `cost_items_no_reference` | integer | Items with no published range (never penalised) |
| `cost_flagged_items` | string | Pipe-separated procedure keys of the items above range; empty when none |
| `clinic_id` | string | Fictitious clinic id |
| `clinic_verified` | bool | Whether that clinic is in the verified registry |
| `account_age_days` | integer | Age of the posting account (rule treats < 30 as new) |
| `description_source` | string | `real` (PetFinder.my adoption text) or `template` (generated scam text) |
| `description_chars` | integer | Length of the description |
| `truth_*` | bool | Ground-truth flag per rule, as built: `reused_photo`, `species_mismatch`, `text_anomalous`, `cost_out_of_range`, `clinic_unverified`, `new_account` |
| `rules_fired` | string | Pipe-separated rules that fired on the computed signals |
| `predicted_status` | string | Status given by `trust_rules.py` |
| `payout_blocked` | bool | `blocked`, or clinic unverified |

## Licence and credit

The scenario construction, labels, signals, rules and this documentation are released under **CC BY 4.0**.

- The 50 real descriptions and the photo file names come from the **PetFinder.my Adoption Prediction** competition
  data (Kaggle, 2019, PetFinder.my). Please respect that competition's data rules when you reuse them; the photos are
  not redistributed here.
- The price reference cites its five public sources inside `vet_price_reference.json`.

Built by Jose Alfonso Guerrero Juarez (@ajuarez93) for the PetFinder.my "AI Fur Good" work (Kaggle, December 2026).


## Description texts are not included

Fifty of the sixty scenarios used real adoption texts from the PetFinder.my Adoption Prediction competition data as their
description. Those texts are not ours to redistribute, so `scenarios.json` ships with the `description` field replaced by a
placeholder. The CSV keeps only `description_source`, `description_chars` and the model score `text_score`, which is all
the rules need. To rebuild the texts for your own experiments, join `scenarios.json` back to the competition data on
Kaggle under that competition's rules.

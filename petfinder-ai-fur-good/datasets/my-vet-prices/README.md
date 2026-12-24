# Malaysian veterinary procedure price reference (2026)

Indicative price ranges in Malaysian ringgit (MYR) for **30 common veterinary procedures** in Malaysia, compiled on
2026-12-18 from 5 public web sources. The table was built to power a simple cost-plausibility rule in a trust layer for
pet-rescue fundraising appeals: an itemised cost above the published high end of its range is worth a second look.

## Method

1. Five public Malaysian sources were read on 2026-12-18 (two by a pet insurer, one a vet guide, one an article on cat
   fracture costs in Malay, one an area-estimate page of a Kuala Lumpur clinic). They are listed in `sources.csv`.
2. For each procedure, the lowest and the highest price quoted across the sources that mention it were kept as
   `low_myr` and `high_myr`, so ranges are wide on purpose.
3. Each row records the source ids behind it (`sources`, pipe-separated), the species the range applies to
   (`cat`, `dog` or `any`) and the unit the price is quoted per (`visit`, `dose`, `procedure`, `day`, ...).
4. Three procedures were searched and kept **without a range** because none of the sources quotes a usable figure.
   They are listed in `no_reference` of the JSON and below, and the rule that consumed this table never penalises them.

No prices were estimated or interpolated. Everything here can be traced to one of the five sources by its id.

## Files

| File | Content |
|---|---|
| `vet_price_reference.csv` | 30 rows, one per procedure |
| `sources.csv` | 5 rows, the sources behind the ranges |
| `vet_price_reference.json` | Original JSON: `currency`, `rule`, `accessed`, `sources`, `procedures`, `no_reference` |
| `example.ipynb` | Loads the CSV and draws the ranges |

## Columns of `vet_price_reference.csv`

| Column | Type | Meaning |
|---|---|---|
| `key` | string | Stable identifier (snake_case), the one used in code |
| `label` | string | Human-readable name, with the qualifier when the price is per dose, per tooth, per day... |
| `species` | string | `cat`, `dog` or `any` |
| `low_myr` | integer | Lowest price quoted across the sources, MYR |
| `high_myr` | integer | Highest price quoted across the sources, MYR |
| `unit` | string | What one price covers: `visit`, `dose`, `series`, `tablet`, `procedure`, `test`, `study`, `day`, `course`, `tooth`, `episode`, `chip` |
| `sources` | string | Pipe-separated source ids (`S1|S2`) that map to `sources.csv` |
| `note` | string | Caveat derived from the label (per tooth, 3-dose series, total stay...); empty when there is none |

## Columns of `sources.csv`

| Column | Meaning |
|---|---|
| `id` | `S1`..`S5`, referenced by `vet_price_reference.csv` |
| `name` | Site and page title |
| `url` | Page URL |
| `accessed` | Date the page was read (`2026-12-18` for all five; publication dates of the pages were not recorded) |

## Procedures without a reference

These were looked for and are deliberately **not** in the CSV because no source quotes a range:

| key | label | species |
|---|---|---|
| `fip_treatment` | FIP antiviral treatment | cat |
| `tick_fever_treatment` | Tick fever (ehrlichiosis) treatment | dog |
| `mange_treatment` | Skin / mange treatment course | any |

## How the rule used it

`amount > high_myr x 1.2` raises a review; items whose procedure has no range (or whose range is for another species)
are reported as "no reference" and never penalised. On 60 synthetic appeals, this caught 10 of 10 inflated items with 0
false flags on 50 in-range appeals (see the companion dataset *Rescue appeal trust scenarios (synthetic, 60 cases)*).

## Limits

- **Indicative, not a tariff.** The sources are consumer-facing pages (two from a pet insurer, one an area-estimate
  page of a single clinic). They are not a survey of clinics and not an official price list.
- **One snapshot.** All pages were read on 2026-12-18. Prices change; the file is dated for that reason.
- **Wide ranges.** Government clinics and private clinics, Klang Valley and other states, are mixed in the same row.
  The union of ranges is good for a "clearly above anything published" check and poor for estimating a fair price.
- **Coverage.** 30 procedures. Specialist, oncology and chronic-disease costs are mostly absent.
- **No clinic, person or real appeal appears in this dataset.**

## Licence and credit

This compilation is released under **CC BY 4.0**. The figures belong to the pages that published them; please cite them
when you use the numbers:

- Oyen, *Vet Costs in Malaysia 2026: Government vs Private Clinic Price Comparison*, https://www.oyen.my/post/vet-cost-malaysia-2026
- Malaysia4u, *Vet Malaysia Guide 2026*, https://malaysia4u.com/vet-guide
- Oyen, *How Much Does It Cost To Own A Cat or Dog in Malaysia?*, https://www.oyen.my/post/costs-of-owning-a-pet-in-malaysia-and-how-to-manage-unexpected-expenses
- Oyen, *Kos Rawatan Patah Tulang Kucing di Malaysia*, https://www.oyen.my/pos/kos-rawatan-patah-tulang-kucing
- Doktor Haiwan, *Veterinary Services Kuala Lumpur*, https://doktorhaiwan.com.my/veterinary-services-kuala-lumpur-en/

Compiled by Jose Alfonso Guerrero Juarez (@ajuarez93) for the PetFinder.my "AI Fur Good" work (Kaggle, December 2026).

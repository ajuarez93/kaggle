# Santa 2026 - The Elf Calculator

Competition: https://www.kaggle.com/competitions/santa-2026 (Featured, USD 50,000, closes 2027-01-28 23:59 UTC).
Goal of this folder: a cheap but valid participation entry built from public, permissively
licensed program pools, with an exact local validator. No search runs here.

## The task

`puzzles.csv` has 1,000 puzzles (`scored_0001` .. `scored_1000`). Each puzzle gives
`starting_values` (1 to 8 values, loaded into r0, r1, ...), a list of `targets` (26,902 in
total), a `value_limit` and `registers` (48 for every puzzle).

A program is a JSON list of instructions `[op, i, j, d]`, meaning `r[d] = r[i] op r[j]`,
with `op` in `+ - * /`. Rules:

- Both sources must already hold a value; they are read before `d` is written.
- Every result is an integer with `1 <= result <= value_limit`.
- Subtraction needs `a > b`; division must be exact.
- Every target must appear in some register at some point (any order; it may be overwritten).
- At most 4,096 instructions and 128 KiB of program text.

Score = total number of instructions over the 1,000 programs (lower is better).
Submission: CSV `id,program`. One invalid program rejects the whole file.

## Files

| File | Purpose |
|---|---|
| `validate.py` | Exact validator and scorer. `python3 validate.py puzzles.csv submission.csv` |
| `merge.py` | Collects public programs, picks the shortest valid one per puzzle, polishes, re-validates and writes the CSV. `python3 merge.py puzzles.csv DATASETS_DIR submission.csv` |
| `optimize.py` | Exact DAG optimiser (node removal, multi-consumer and cone rebuilds, depth <= 3). See section below. |
| `submission.csv` | Output (git-ignored, like all CSVs in this repo). |

Data lives outside the repo, on the external SSD:
`/Volumes/PortableSSD/dev/kaggle-data/santa-2026/comp` (competition files) and
`/Volumes/PortableSSD/dev/kaggle-data/santa-2026/ds` (one folder per public dataset, `owner__slug`).

## Method

1. `validate.py` replays each program and enforces every rule above. Check: the official
   `sample_submission.csv` scores **1,490,379**, the expected value.
2. `merge.py` reads every CSV with `id` and `program` columns in the allowed dataset folders
   (20,663 candidate rows), validates each one and keeps the shortest valid program per puzzle.
3. Polish per puzzle, each step re-validated: dead-code elimination (drop instructions whose
   result is never read and is not the first appearance of a target), greedy removal of single
   instructions, and register compaction (renumber non-start registers by first write).
4. Final re-validation of the whole file.

## Sources and licences

Licences read with `kaggle datasets metadata`.

| Dataset | Licence |
|---|---|
| rosswade/santa-2026-elf-calculator-proved | CC0-1.0 |
| alexchilton/santa-2026-rudolph-programs | CC0-1.0 |
| zhurunda/santa-2026-verified-frontier-programs | CC0-1.0 |
| asteriospanoras/santa-2026-elf-programs-and-experiments | Apache-2.0 |
| ishankarnick/santa-2026-frontier-programs | Apache-2.0 |
| evgendvorkin/santa-2026-arithmetic-program-atlas | Apache-2.0 |
| kmmmvs/santa-2026-improver-programs | Apache-2.0 |
| konbu17/santa-2026-elf-calculator-programs | Apache-2.0 |
| ozertuu/santa-2026-sota-portfolio-programs | Apache-2.0 |
| prvsiyan/santa-is-not-happy-programs | Apache-2.0 |
| raunakdey07/santa-2026-solver | Apache-2.0 |
| sefacicek46/santa-2026-hyperwalk-programs-127988 | Apache-2.0 |
| sefacicek46/santa-2026-verified-excess0-lineages-pool | Apache-2.0 |

Downloaded but excluded: boruikang/santa-2026-leaderboard-and-baseline-intel (CC-BY-SA-4.0,
share-alike) and georgymamarin/santa-2026-two-program-lineages (licence "other").

## Result (2026-12-18)

- Merged score: **124,309** (all 1,000 programs valid locally).
- Dead-code elimination and greedy removal saved 0 instructions: the public programs are
  already free of dead code.
- Three sources reach the best length on all 1,000 puzzles (ishankarnick, ozertuu, sefacicek46
  hyperwalk); no source has a best program that no other source has. The file uses
  alexchilton (CC0) for 928 puzzles and ishankarnick (Apache-2.0) for 72.

## Own search: optimize.py (2026-12-18/19, result: 0 instructions)

Goal: win at least 1 instruction to drop below the 195-team tie at 124,309 (bronze cutoff).

Analysis. Overhead = instructions minus distinct targets not in the start values:
97,411 of 124,309. 907 puzzles have overhead > 20; the worst are puzzles with 31-32
targets near 1e18 built from 1-5 small start values (about 8 instructions per target).

Method (`optimize.py`, exact, every candidate re-validated with `validate.check_program`):
the program becomes a DAG (one node per instruction). For each node it tries

1. remove the node and rebuild each consumer with one instruction (or reuse an equal value);
2. remove a node with 2-5 consumers plus the ancestors used only by them, and rebuild each
   consumer with up to 3 instructions, kept only if the total is smaller;
3. rebuild a node together with its private cone (ancestors used only by it) with fewer
   instructions, search depth up to 3 (meet in the middle: invert the last operation and
   look up a hash of all one-instruction values).

Operands may be any value that does not depend on the removed nodes, including values that
the original program computes later; the result is re-sorted topologically and
re-allocated to 48 registers. A self-test with an injected redundant 3-instruction
sequence is removed correctly (-2).

Input: all 2,783 distinct valid public programs of best length (2,044) or best + 1 (739)
from the allowed datasets, not only the submitted one.

Runs: private Kaggle CPU kernels `ajuarez93/santa-2026-dag-optimiser-shard-{0,1,2}`
(4 cores each), inputs in private dataset `ajuarez93/santa-2026-opt-inputs`. Wave 1
(2 shards, depth 3 cones, depth 2 multi) and wave 2 (3 shards, depth 3 everywhere, all jobs
finished, about 15-20 min per shard).

Result: **0 instructions gained** on every family and every variant; merged output still
124,309, 0 invalid. The public frontier is already a local optimum for these neighbourhoods
(depth <= 3 rebuilds of single nodes, multi-consumer nodes and private cones). A gain needs
larger moves (rebuilding several targets jointly, depth 4+, or LNS/CP-SAT over whole puzzles).
`submission_v2.csv` was not written because it would be identical to `submission.csv`.

## Limitations

- This is the public frontier; thousands of teams submit the same or a better file, so it is a
  participation entry, not a medal entry.
- The public datasets aggregate programs from other authors. Their stated licence is taken as
  is; the full provenance chain was not audited.
- Further gains need real search (LNS, ILS, CP-SAT) on the weakest puzzles, which needs many
  CPU hours and is out of scope here.

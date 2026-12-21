# elf_lns: math notes (Santa 2026, The Elf Calculator)

## Model
A program is a straight-line program (SLP). In SSA form, each instruction is a node
`v = a op b` over earlier nodes. Registers do not matter during search. At the end,
register allocation follows program order: a value lives from its write to its last read,
and the start values keep r0..r(k-1). Greedy lowest-free assignment uses exactly
max-live registers, so a program is valid if max-live <= 48. Equal values are merged
(redirect to the first one) and dead code is removed after every move.

## Structure seen in the frontier (puzzle 0001, 214 instr, 32 targets)
- A shared basis of small helpers (< 1e9) is built from the start values.
- Each target T (1e14-1e15) closes as `X*Y +- Z`: 93% of closings in independent puzzles
  are + or -, with a bit gap of about 20 between the operands.
- Exclusive (private) cones are small. Over 124,309 nodes, the private cone size
  distribution is 1: 88.0k, 2: 21.5k, 3: 8.5k, 4: 3.7k, 5: 1.7k, 6: 0.7k, 7+: 0.2k.
  Most cost sits in shared helpers, not in the private part of one target.

## Moves (all keep every value that the rest of the program reads)
1. Connected-set re-synthesis: remove a connected set D (|D| <= k) and re-make the
   required values R (values read outside D, plus targets made only in D) in <= |D|-1
   steps. The pool is every node outside D and outside D's forward cone.
2. Two-cone union: remove the upper private sub-cones of two nodes (total <= 6), so that
   both can share one new intermediate.
3. Shared helper: a new value h, one or two steps from the pool, such that m >= 2 nodes u
   can each be redefined as `u = h op p`. Gain = sum(private cone(u) - 1) - cost(h).
   The candidates are grouped by h from the backward inverses of every u
   (h in {u-p, u+p, p-u, u/p, u*p, p/u}). This takes O(n^2) per program.
4. Full private-cone rebuild: v's whole private cone re-made in <= 4 (stage B: 5) steps.

## Synthesis (meet in the middle)
- F1 = every one-step value of the pool. It is a global hash map value -> witness pair,
  built once per program state. A witness counts only if both operands are still in the pool.
- Backward set B(t) = the 6 inverses of t against every pool value.
- Producing a required value directly is always safe. Any solution must produce it,
  so it can come first.
- Depth 2: B(t) ∩ F1. Depth 3 is complete for one target, with 3 shapes:
  (A) x in B(t)∩F1; (B) chain x -> y -> t, x in B(B(t))∩F1;
  (C) t = x op x2 with x in F1 and x2 in F1 or one step from x.
  Depth 4 recurses with A/B/C one more level (incomplete; bounded by a work cap).
- Every accepted program goes through clean, allocation (<= 48 registers) and an exact
  simulator with validate.py semantics. The final CSV is checked again with validate.py.

## Seeds
Each search starts from every distinct public program (from the allowed CC0/Apache
datasets only) whose length is <= best + 2. Distinct = a different set of computed values.
There are 2,092 seeds for 1,000 puzzles (`seeds.py`).

## Results
- Local checks: naive sample 1,490,379 -> 1,456,059 in 30 s. A weak 169,463 file improves
  by -201 in 83 s with the helper move alone. The frontier (124,309), all moves,
  local runs: 0 gain.
- A public analysis (EricZzzz-sleep/Elf-Calculator) agrees: 96% of real frontier wins
  need new nodes at depth >= 4, found by exhaustive GPU search. The median public move
  rebuilds 63% of the values (georgymamarin README). The frontier is a local optimum
  for small LNS moves.
- Kaggle run (private kernel ajuarez93/santa-2026-rust-lns, 4 CPU, 10,255 s):
  stage A covered 1,290 of 2,092 seeds, stage B the 290 largest. 124,309 -> 124,309,
  0 gain. submission_rust.csv = the baseline programs, validate.py: 0 invalid.
- Next step, if any: an exhaustive depth-4/5 chain search (GPU or many CPU hours) on
  the ~2,600 private cones of size >= 5, or full rebuilds with new shared bases.
  This engine's local moves cannot do it.

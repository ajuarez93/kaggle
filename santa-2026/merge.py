#!/usr/bin/env python3
"""Merge public permissive-licence program pools into one submission.

For each puzzle:
  1. Collect every candidate program from every CSV (columns `id`, `program`) found
     in the allowed dataset folders.
  2. Keep the shortest program that passes validate.check_program.
  3. Polish it: dead-code elimination, then greedy single-instruction removal
     (each removal is kept only if the program still validates), then register
     compaction (renumber non-start registers by first write; must stay valid).
  4. Re-validate the final program.

Usage:
  python3 merge.py PUZZLES_CSV DATASETS_DIR OUT_CSV
"""
import csv
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate import check_program, load_puzzles  # noqa: E402

csv.field_size_limit(10 ** 9)

# Dataset folder (owner__slug) -> licence, as read from `kaggle datasets metadata`.
# Excluded on purpose: boruikang/... (CC-BY-SA-4.0, share-alike),
# georgymamarin/... (licence "other", terms unclear).
ALLOWED = {
    "rosswade__santa-2026-elf-calculator-proved": "CC0-1.0",
    "alexchilton__santa-2026-rudolph-programs": "CC0-1.0",
    "zhurunda__santa-2026-verified-frontier-programs": "CC0-1.0",
    "asteriospanoras__santa-2026-elf-programs-and-experiments": "Apache-2.0",
    "ishankarnick__santa-2026-frontier-programs": "Apache-2.0",
    "evgendvorkin__santa-2026-arithmetic-program-atlas": "Apache-2.0",
    "kmmmvs__santa-2026-improver-programs": "Apache-2.0",
    "konbu17__santa-2026-elf-calculator-programs": "Apache-2.0",
    "ozertuu__santa-2026-sota-portfolio-programs": "Apache-2.0",
    "prvsiyan__santa-is-not-happy-programs": "Apache-2.0",
    "raunakdey07__santa-2026-solver": "Apache-2.0",
    "sefacicek46__santa-2026-hyperwalk-programs-127988": "Apache-2.0",
    "sefacicek46__santa-2026-verified-excess0-lineages-pool": "Apache-2.0",
    "leoprovorov__santa-2026-ice-and-fire-programs": "CC0-1.0",
    "goodpjw2008__santa-2026-dag-lns-programs": "Apache-2.0",
}


def collect(ds_dir):
    """Yield (source_name, puzzle_id, program_text)."""
    for folder in sorted(ALLOWED):
        root = os.path.join(ds_dir, folder)
        if not os.path.isdir(root):
            print("missing source folder:", folder)
            continue
        for dirpath, _, files in os.walk(root):
            for fn in sorted(files):
                if not fn.endswith(".csv"):
                    continue
                path = os.path.join(dirpath, fn)
                with open(path, newline="") as f:
                    reader = csv.DictReader(f)
                    if not reader.fieldnames or "id" not in reader.fieldnames \
                            or "program" not in reader.fieldnames:
                        continue
                    for row in reader:
                        pid = row.get("id") or ""
                        prog = row.get("program") or ""
                        if pid.startswith("scored_") and prog.startswith("["):
                            yield folder, pid, prog


def dead_code_elim(puzzle, prog):
    """Drop instructions whose result is never read and is not a needed target.

    A write counts as a target producer only for the first time a target value
    appears (later duplicates are not needed).
    """
    targets = set(puzzle["targets"])
    nreg = puzzle["registers"]
    regs = [None] * nreg
    for k, v in enumerate(puzzle["start"]):
        regs[k] = v
    seen = set(v for v in regs if v is not None)
    first_target = [False] * len(prog)
    for pc, (op, i, j, d) in enumerate(prog):
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        regs[d] = v
        if v in targets and v not in seen:
            first_target[pc] = True
        seen.add(v)
    live = set()  # registers whose current value is read later
    keep = [False] * len(prog)
    for pc in range(len(prog) - 1, -1, -1):
        op, i, j, d = prog[pc]
        if first_target[pc] or d in live:
            keep[pc] = True
            live.discard(d)
            live.add(i)
            live.add(j)
    return [ins for ins, k in zip(prog, keep) if k]


def greedy_remove(puzzle, prog):
    """Try to delete each instruction (back to front); keep deletions that validate."""
    pc = len(prog) - 1
    while pc >= 0:
        trial = prog[:pc] + prog[pc + 1:]
        if check_program(puzzle, trial)[0]:
            prog = trial
        pc -= 1
    return prog


def compact_registers(puzzle, prog):
    """Renumber non-start registers in order of first write (does not change length)."""
    k = len(puzzle["start"])
    mapping = {r: r for r in range(k)}
    nxt = k
    out = []
    for op, i, j, d in prog:
        if d not in mapping:
            mapping[d] = nxt
            nxt += 1
        out.append([op, mapping[i], mapping[j], mapping[d]])
    return out


def main(puzzles_path, ds_dir, out_path):
    puzzles = load_puzzles(puzzles_path)
    best = {}  # pid -> (len, source, prog list)
    n_cand = Counter()
    n_invalid = Counter()
    cache = {}  # (pid, text) -> (ok, n, prog)
    src_best = defaultdict(dict)  # pid -> {src: shortest valid length}
    for src, pid, text in collect(ds_dir):
        if pid not in puzzles:
            continue
        n_cand[src] += 1
        key = (pid, text)
        if key not in cache:
            try:
                prog = json.loads(text)
                ok, n, _ = check_program(puzzles[pid], prog, text=text)
            except ValueError:
                prog, ok, n = None, False, 0
            cache[key] = (ok, n, prog)
        ok, n, prog = cache[key]
        if not ok:
            n_invalid[src] += 1
            continue
        if n < src_best[pid].get(src, 10 ** 9):
            src_best[pid][src] = n
        if pid not in best or n < best[pid][0]:
            best[pid] = (n, src, prog)

    missing = sorted(set(puzzles) - set(best))
    if missing:
        sys.exit("no valid candidate for %d puzzles, e.g. %s" % (len(missing), missing[:5]))

    raw_total = sum(v[0] for v in best.values())
    dce_saved = greedy_saved = 0
    contrib = Counter()
    contrib_instr = Counter()
    rows = []
    for pid in sorted(puzzles):
        n0, src, prog = best[pid]
        p = puzzles[pid]
        p1 = dead_code_elim(p, prog)
        if not check_program(p, p1)[0]:
            p1 = prog
        p2 = greedy_remove(p, p1)
        p3 = compact_registers(p, p2)
        if not check_program(p, p3)[0]:
            p3 = p2
        ok, n, err = check_program(p, p3)
        assert ok, (pid, err)
        dce_saved += n0 - len(p1)
        greedy_saved += len(p1) - len(p2)
        contrib[src] += 1
        contrib_instr[src] += n
        rows.append((pid, json.dumps(p3, separators=(",", ":"))))

    reach = Counter()
    alone = Counter()
    for pid, d in src_best.items():
        m = min(d.values())
        winners = [s_ for s_, n_ in d.items() if n_ == m]
        for s_ in winners:
            reach[s_] += 1
        if len(winners) == 1:
            alone[winners[0]] += 1

    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        w.writerows(rows)

    total = sum(len(json.loads(r[1])) for r in rows)
    print("candidates read per source (valid/invalid):")
    for src in sorted(n_cand):
        print("  %-60s %6d  invalid=%d  [%s]" % (src, n_cand[src], n_invalid[src], ALLOWED[src]))
    print("puzzles where the source reaches the best length (ties count for all) / alone:")
    for src in sorted(n_cand, key=lambda x: -reach[x]):
        print("  %-60s %4d  alone=%d" % (src, reach[src], alone[src]))
    print("program actually written, first source in alphabetical order on ties (puzzles, instructions):")
    for src, c in contrib.most_common():
        print("  %-60s %4d  %7d" % (src, c, contrib_instr[src]))
    print("raw best total=%d  dce_saved=%d  greedy_saved=%d  final total=%d"
          % (raw_total, dce_saved, greedy_saved, total))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])

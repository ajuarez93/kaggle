#!/usr/bin/env python3
"""Collect distinct seed programs per puzzle (length <= best + SLACK) from the allowed
CC0/Apache public datasets plus the current submission. Distinct = different set of values.
Usage: python3 seeds.py PUZZLES DS_DIR SUBMISSION OUT_CSV [SLACK=2] [MAX_PER_PUZZLE=6]"""
import csv, json, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from validate import load_puzzles, check_program
from merge import collect
csv.field_size_limit(10 ** 9)
puz_path, ds_dir, sub_path, out = sys.argv[1:5]
slack = int(sys.argv[5]) if len(sys.argv) > 5 else 2
cap = int(sys.argv[6]) if len(sys.argv) > 6 else 6
P = load_puzzles(puz_path)

def values(p, prog):
    regs = {i: v for i, v in enumerate(p["start"])}
    out = set()
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        regs[d] = v
        out.add(v)
    return frozenset(out)

cands = {}
rows = list(collect(ds_dir))
with open(sub_path, newline="") as f:
    for r in csv.DictReader(f):
        rows.append((r["id"], r["program"], "submission"))
for row in rows:
    pid, text = (row[1], row[2]) if row[2] != "submission" else (row[0], row[1])
    if pid not in P:
        continue
    try:
        prog = json.loads(text)
    except Exception:
        continue
    ok, n, _ = check_program(P[pid], prog)
    if ok:
        cands.setdefault(pid, []).append((n, prog))
tot = 0
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "program"])
    for pid in sorted(P):
        lst = sorted(cands[pid], key=lambda x: x[0])
        best = lst[0][0]
        seen = set()
        k = 0
        for n, prog in lst:
            if n > best + slack or k >= cap:
                break
            vs = values(P[pid], prog)
            if vs in seen:
                continue
            seen.add(vs)
            w.writerow([pid, json.dumps(prog, separators=(",", ":"))])
            k += 1
        tot += k
print("seeds", tot)

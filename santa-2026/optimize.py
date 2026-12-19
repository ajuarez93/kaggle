#!/usr/bin/env python3
"""Exact local optimiser for Santa 2026 programs (DAG node elimination).

A program is turned into a DAG: one node per start value and one node per instruction
(value, op, two operand nodes). The optimiser then tries, for every instruction node n:

  phase 1  Remove n. Every consumer c of n must be re-derived with ONE instruction
           x op y from values that do not depend on n (any node outside desc(n), also
           nodes that come later in the program; the schedule is re-sorted). If c's value
           already exists elsewhere, c is dropped and its consumers are redirected.
           Then dead code is removed. Net gain >= 1 instruction.
  multi    Remove n with 2..5 consumers. D = n, its consumers and every ancestor used
           only inside that set. Each consumer is rebuilt with <= 2 instructions (<= 3 with --phase2) from
           values outside desc(n) and D; accepted if the new count is < |D|.
  cone     D = node c plus its private cone (ancestors used only by c). c is rebuilt
           with fewer than |D| instructions, search depth <= 3 (--phase2; else 2):
           depth 1 x op y; depth 2 x op (a op b); depth 3 (a op b) op (c op d) and
           x op (z op (a op b)), all over values outside desc(c) and D, found by
           inverting the last operation and hashing the one-op value set (meet in the
           middle).

Each candidate is rescheduled (topological order that keeps the original order where
possible), register-allocated (48 registers, linear scan) and accepted only if
validate.check_program accepts it and it is shorter. Repeats until no gain.

Usage:
  IN_CSV: columns id, program (optional delta); several rows per id are allowed.
  python3 optimize.py PUZZLES_CSV IN_CSV OUT_CSV [--phase2] [--workers N] [--budget SEC_PER_JOB]
                       [--minutes TOTAL] [--ids a,b]
"""
import csv
import heapq
import json
import os
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate import check_program, load_puzzles  # noqa: E402

csv.field_size_limit(10 ** 9)


def apply(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b if a > b else None
    if op == "*":
        return a * b
    return a // b if b and a % b == 0 else None


class Dag:
    def __init__(self, puzzle, program):
        self.limit = puzzle["limit"]
        self.nreg = puzzle["registers"]
        self.S = len(puzzle["start"])
        self.targets = set(puzzle["targets"]) - set(puzzle["start"])
        # node: [val, op, a, b, pos]; start nodes have op None
        self.nodes = {}
        for k, v in enumerate(puzzle["start"]):
            self.nodes[k] = [v, None, None, None, -1.0]
        reg = list(range(self.S)) + [None] * (self.nreg - self.S)
        nid = self.S
        for pos, (op, i, j, d) in enumerate(program):
            a, b = reg[i], reg[j]
            v = apply(op, self.nodes[a][0], self.nodes[b][0])
            self.nodes[nid] = [v, op, a, b, float(pos)]
            reg[d] = nid
            nid += 1
        self.next_id = nid

    def copy(self):
        d = Dag.__new__(Dag)
        d.limit, d.nreg, d.S, d.targets = self.limit, self.nreg, self.S, self.targets
        d.nodes = {k: list(v) for k, v in self.nodes.items()}
        d.next_id = self.next_id
        return d

    def consumers(self):
        cons = {k: [] for k in self.nodes}
        for k, (v, op, a, b, p) in self.nodes.items():
            if op is not None:
                cons[a].append(k)
                if b != a:
                    cons[b].append(k)
        return cons

    def producers(self):
        prod = {}
        for k, nd in self.nodes.items():
            prod.setdefault(nd[0], []).append(k)
        return prod

    def dce(self):
        while True:
            cons = self.consumers()
            prod = self.producers()
            dead = []
            for k, nd in self.nodes.items():
                if nd[1] is None or cons[k]:
                    continue
                v = nd[0]
                if v in self.targets:
                    others = [m for m in prod[v] if m != k]
                    if not others:
                        continue
                    # keep the earliest producer of a target value
                    if all(self.nodes[m][4] > nd[4] for m in others):
                        continue
                dead.append(k)
            if not dead:
                return
            del self.nodes[dead[0]]

    def to_program(self):
        """Topological order (priority = pos), linear-scan register allocation."""
        indeg, cons = {}, self.consumers()
        for k, nd in self.nodes.items():
            if nd[1] is not None:
                indeg[k] = len({nd[2], nd[3]} - set(range(self.S)))
        heap = [(self.nodes[k][4], k) for k, d in indeg.items() if d == 0]
        heapq.heapify(heap)
        order = []
        while heap:
            _, k = heapq.heappop(heap)
            order.append(k)
            for c in cons[k]:
                indeg[c] -= 1
                if indeg[c] == 0:
                    heapq.heappush(heap, (self.nodes[c][4], c))
        if len(order) != len(indeg):
            return None
        posof = {k: i for i, k in enumerate(order)}
        last = {}
        for k in list(range(self.S)) + order:
            last[k] = -1
        for i, k in enumerate(order):
            nd = self.nodes[k]
            last[nd[2]] = max(last[nd[2]], i)
            last[nd[3]] = max(last[nd[3]], i)
        regof = {k: k for k in range(self.S)}
        free = [r for r in range(self.S, self.nreg)]
        free += [k for k in range(self.S) if last[k] < 0]
        heapq.heapify(free)
        prog = []
        for i, k in enumerate(order):
            nd = self.nodes[k]
            ra, rb = regof[nd[2]], regof[nd[3]]
            for s in {nd[2], nd[3]}:
                if last[s] == i:
                    heapq.heappush(free, regof[s])
            if not free:
                return None
            rd = heapq.heappop(free)
            regof[k] = rd
            prog.append([nd[1], ra, rb, rd])
            if last[k] < 0:
                heapq.heappush(free, rd)
        _ = posof
        return prog


def desc(cons, n):
    seen, st = {n}, [n]
    while st:
        k = st.pop()
        for c in cons[k]:
            if c not in seen:
                seen.add(c)
                st.append(c)
    return seen


def dead_set(dag, cons, n):
    """n (a node or a set of nodes) plus ancestors that become dead (no other
    consumer, not a needed target)."""
    prod = dag.producers()
    D = set(n) if isinstance(n, (set, list, tuple)) else {n}
    st = list(D)
    while st:
        k = st.pop()
        nd = dag.nodes[k]
        for a in {nd[2], nd[3]}:
            if a is None or a in D or dag.nodes[a][1] is None:
                continue
            if all(c in D for c in cons[a]):
                v = dag.nodes[a][0]
                if v in dag.targets and len(prod[v]) == 1:
                    continue
                D.add(a)
                st.append(a)
    return D


def one_op(t, V, limit):
    """All (op, x_node, y_node) with val(x) op val(y) == t, values from dict V."""
    out = []
    for x, nx in V.items():
        y = t - x
        if y > 0 and y in V:
            out.append(("+", nx, V[y]))
        y = x - t
        if y > 0 and y in V:
            out.append(("-", nx, V[y]))
        if t % x == 0 and (t // x) in V:
            out.append(("*", nx, V[t // x]))
        if x % t == 0 and (x // t) in V:
            out.append(("/", nx, V[x // t]))
        if len(out) >= 6:
            break
    return out


def avail_values(dag, excl):
    V = {}
    for k, nd in sorted(dag.nodes.items(), key=lambda kv: kv[1][4]):
        if k not in excl and nd[0] not in V:
            V[nd[0]] = k
    return V


def try_phase1(dag, puzzle, n, cons, cur_len):
    prod = dag.producers()
    v = dag.nodes[n][0]
    if v in dag.targets and len(prod[v]) == 1:
        return None
    excl = desc(cons, n)
    V = avail_values(dag, excl)
    new = dag.copy()
    del new.nodes[n]
    for c in cons[n]:
        tc = dag.nodes[c][0]
        if tc in V:  # value exists elsewhere: drop c, redirect its consumers
            m = V[tc]
            for k2 in cons[c]:
                nd = new.nodes[k2]
                if nd[2] == c:
                    nd[2] = m
                if nd[3] == c:
                    nd[3] = m
            del new.nodes[c]
            continue
        ds = one_op(tc, V, dag.limit)
        if not ds:
            return None
        op, x, y = ds[0]
        nd = new.nodes[c]
        nd[1], nd[2], nd[3] = op, x, y
    return finish(new, puzzle, cur_len)


def inv(t, x, limit):
    """(op, y, x_left): t == x op y (x_left) or t == y op x (not x_left)."""
    out = [("+", t - x, True), ("-", x - t, True), ("-", t + x, False)]
    if t % x == 0:
        out.append(("*", t // x, True))
    if x % t == 0:
        out.append(("/", x // t, True))
    if t * x <= limit:
        out.append(("/", t * x, False))
    return [o for o in out if 1 <= o[1] <= limit]


def build_l1(V, limit):
    """value -> (op, a_node, b_node) for every one-op value not already in V."""
    L1 = {}
    vals = list(V.items())
    for i, (a, na) in enumerate(vals):
        for b, nb in vals[i:]:
            for op, v, l, r in (("+", a + b, na, nb), ("*", a * b, na, nb)):
                if v <= limit and v not in V and v not in L1:
                    L1[v] = (op, l, r)
            hi, lo, nh, nl = (a, b, na, nb) if a >= b else (b, a, nb, na)
            if hi > lo:
                v = hi - lo
                if v not in V and v not in L1:
                    L1[v] = ("-", nh, nl)
            if hi % lo == 0:
                v = hi // lo
                if v not in V and v not in L1:
                    L1[v] = ("/", nh, nl)
    return L1


def search(t, V, L1, limit, maxdepth):
    """Shortest (<= maxdepth) expression for t over V. Returns a list of
    (val, op, left, right) with operands ("v", node) or ("n", index into list)."""
    for x, nx in V.items():
        for op, y, xl in inv(t, x, limit):
            if y in V:
                l, r = (("v", nx), ("v", V[y])) if xl else (("v", V[y]), ("v", nx))
                return [(t, op, l, r)]
    if maxdepth < 2:
        return None

    def from_l1(y):
        op, a, b = L1[y]
        return (y, op, ("v", a), ("v", b))

    def two(y):
        """Two-op expression for y (y = x op w, w in L1), or None."""
        for x, nx in V.items():
            for op, w, xl in inv(y, x, limit):
                if w in L1:
                    e = from_l1(w)
                    l, r = (("v", nx), ("n", 0)) if xl else (("n", 0), ("v", nx))
                    return [e, (y, op, l, r)]
        for w, op in ((y // 2, "+"),):
            if y % 2 == 0 and w in L1:
                return [from_l1(w), (y, op, ("n", 0), ("n", 0))]
        s = int(round(y ** 0.5)) if y < 1 << 100 else None
        if s and s * s == y and s in L1:
            return [from_l1(s), (y, "*", ("n", 0), ("n", 0))]
        return None

    e = two(t)
    if e or maxdepth < 3:
        return e
    # depth 3, form (ii): t = y1 op y2, y1, y2 in L1
    for y1 in L1:
        for op, y2, xl in inv(t, y1, limit):
            if y2 in L1 and y2 != y1:
                e1, e2 = from_l1(y1), from_l1(y2)
                l, r = (("n", 0), ("n", 1)) if xl else (("n", 1), ("n", 0))
                return [e1, e2, (t, op, l, r)]
    # depth 3, form (i): t = x op y, y two ops over V
    for x, nx in V.items():
        for op, y, xl in inv(t, x, limit):
            if y in L1:
                continue
            sub = two(y)
            if sub:
                l, r = (("v", nx), ("n", 1)) if xl else (("n", 1), ("v", nx))
                return sub + [(t, op, l, r)]
    return None


def try_cone(dag, puzzle, c, cons, cur_len, maxdepth=3):
    """Rebuild node c (and its private cone) with fewer instructions."""
    D = dead_set(dag, cons, c)
    k = len(D)  # nodes removed (c and its private ancestors)
    if k < 2:
        return None
    excl = desc(cons, c) | D
    V = avail_values(dag, excl)
    depth = min(maxdepth, k - 1)
    L1 = build_l1(V, dag.limit) if depth >= 2 else {}
    expr = search(dag.nodes[c][0], V, L1, dag.limit, depth)
    if expr is None or len(expr) >= k:
        return None
    new = dag.copy()
    for m in D:
        if m != c:
            del new.nodes[m]
    base = dag.nodes[c][4]
    ids = []
    for idx, (val, op, l, r) in enumerate(expr):
        ops = [x[1] if x[0] == "v" else ids[x[1]] for x in (l, r)]
        if idx == len(expr) - 1:
            nid = c
            new.nodes[c][1:4] = [op, ops[0], ops[1]]
        else:
            nid = new.next_id
            new.next_id += 1
            new.nodes[nid] = [val, op, ops[0], ops[1], base - 0.5 + 0.01 * idx]
        ids.append(nid)
    return finish(new, puzzle, cur_len)


def try_multi(dag, puzzle, a, cons, cur_len, maxdepth=2):
    """Remove node a; rebuild each of its 2..5 consumers with <= 2 instructions from
    values outside desc(a) and the joint dead set. Gain = |D| - new instructions."""
    S = sorted(set(cons[a]), key=lambda k: dag.nodes[k][4])
    if not 2 <= len(S) <= 5:
        return None
    prod = dag.producers()
    v = dag.nodes[a][0]
    if v in dag.targets and len(prod[v]) == 1:
        return None
    D = dead_set(dag, cons, set(S) | {a})
    budget = len(D) - 1  # new instructions allowed
    if budget < len(S):
        return None
    excl = desc(cons, a) | D
    V = avail_values(dag, excl)
    L1 = None
    exprs = []
    used = 0
    for idx, s in enumerate(S):
        left = len(S) - idx - 1
        depth = min(maxdepth, budget - used - left)
        if depth < 1:
            return None
        if depth >= 2 and L1 is None:
            L1 = build_l1(V, dag.limit)
        e = search(dag.nodes[s][0], V, L1 or {}, dag.limit, depth)
        if e is None:
            return None
        exprs.append((s, e))
        used += len(e)
    new = dag.copy()
    for m in D:
        if m not in S:
            del new.nodes[m]
    for s, expr in exprs:
        base = dag.nodes[s][4]
        ids = []
        for idx, (val, op, l, r) in enumerate(expr):
            ops = [x[1] if x[0] == "v" else ids[x[1]] for x in (l, r)]
            if idx == len(expr) - 1:
                nid = s
                new.nodes[s][1:4] = [op, ops[0], ops[1]]
            else:
                nid = new.next_id
                new.next_id += 1
                new.nodes[nid] = [val, op, ops[0], ops[1], base - 0.5 + 0.01 * idx]
            ids.append(nid)
    return finish(new, puzzle, cur_len)


def finish(new, puzzle, cur_len):
    new.dce()
    prog = new.to_program()
    if prog is None or len(prog) >= cur_len:
        return None
    ok, n, _ = check_program(puzzle, prog)
    return (prog, new) if ok else None


def optimise(args):
    pid, puzzle, program, phase2, budget, end = args
    t0 = time.time()
    deadline = min(end, t0 + budget)
    best = program
    improved = True
    while improved and time.time() < deadline:
        improved = False
        dag = Dag(puzzle, best)
        cons = dag.consumers()
        for n in sorted(k for k in dag.nodes if dag.nodes[k][1] is not None):
            r = try_phase1(dag, puzzle, n, cons, len(best))
            if r is None:
                r = try_multi(dag, puzzle, n, cons, len(best), 3 if phase2 else 2)
            if r is None:
                r = try_cone(dag, puzzle, n, cons, len(best), 3 if phase2 else 2)
            if r is not None:
                best = r[0]
                improved = True
                break
            if time.time() > deadline:
                break
    return pid, best, len(program) - len(best), time.time() - t0


def main():
    """IN_CSV may hold several programs per id (extra columns are ignored); the
    shortest valid result per id is written to OUT_CSV."""
    argv = sys.argv[1:]
    phase2 = "--phase2" in argv
    workers = int(argv[argv.index("--workers") + 1]) if "--workers" in argv else os.cpu_count()
    budget = float(argv[argv.index("--budget") + 1]) if "--budget" in argv else 1e9
    total = float(argv[argv.index("--minutes") + 1]) * 60 if "--minutes" in argv else 1e9
    ids = argv[argv.index("--ids") + 1].split(",") if "--ids" in argv else None
    puzzles_path, in_path, out_path = argv[:3]
    puzzles = load_puzzles(puzzles_path)
    rows = list(csv.DictReader(open(in_path, newline="")))
    rows = [r for r in rows if ids is None or r["id"] in ids]
    rows.sort(key=lambda r: int(r.get("delta") or 0))
    t0 = time.time()
    end = t0 + total
    jobs = [(r["id"], puzzles[r["id"]], json.loads(r["program"]), phase2, budget, end)
            for r in rows]
    best = {}
    for pid, _, prog, _, _, _ in jobs:
        if pid not in best or len(prog) < len(best[pid]):
            best[pid] = prog
    start_len = {p: len(v) for p, v in best.items()}
    with Pool(workers) as pool:
        for k, (pid, prog, g, dt) in enumerate(pool.imap_unordered(optimise, jobs)):
            if g > 0:
                print("IMPROVED %s -%d -> %d (best before %d) %.1fs"
                      % (pid, g, len(prog), start_len[pid], dt), flush=True)
                if len(prog) < len(best[pid]) and check_program(puzzles[pid], prog)[0]:
                    best[pid] = prog
            if k % 100 == 0:
                gain = sum(start_len[p] - len(v) for p, v in best.items())
                print("done %d/%d gain=%d t=%.0fs" % (k + 1, len(jobs), gain, time.time() - t0),
                      flush=True)
    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in sorted(best):
            w.writerow([pid, json.dumps(best[pid], separators=(",", ":"))])
    print("total gain", sum(start_len[p] - len(v) for p, v in best.items()))


if __name__ == "__main__":
    main()

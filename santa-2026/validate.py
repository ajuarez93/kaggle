#!/usr/bin/env python3
"""Exact local validator and scorer for Kaggle "Santa 2026 - The Elf Calculator".

Rules enforced per program (one program per puzzle):
  * Program is a JSON list of instructions [op, i, j, d], op in {"+", "-", "*", "/"},
    i, j, d integer register indices in [0, registers).
  * Registers r0..r(k-1) start with starting_values; all others start empty.
  * Sources must hold a value (defined) before they are read. Both sources are read
    before the destination is written.
  * Every result is an integer with 1 <= result <= value_limit.
    Subtraction needs a > b; division needs b | a (exact).
  * At most 4,096 instructions and at most 128 KiB (131,072 bytes) of program text.
  * Every target must appear in some register at some point (order does not matter;
    it may be overwritten later).
Score = total number of instructions over all puzzles (lower is better).

Usage:
  python3 validate.py PUZZLES_CSV SUBMISSION_CSV
"""
import csv
import json
import sys

csv.field_size_limit(10 ** 9)

MAX_INSTR = 4096
MAX_BYTES = 128 * 1024
OPS = ("+", "-", "*", "/")


def load_puzzles(path):
    puzzles = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            puzzles[row["id"]] = {
                "start": json.loads(row["starting_values"]),
                "targets": json.loads(row["targets"]),
                "limit": int(row["value_limit"]),
                "registers": int(row["registers"]),
            }
    return puzzles


def check_program(puzzle, program, text=None):
    """Return (ok, n_instructions, error_message). program: list or JSON text."""
    if text is None:
        if isinstance(program, str):
            text = program
        else:
            text = json.dumps(program, separators=(",", ":"))
    if isinstance(program, str):
        try:
            program = json.loads(program)
        except ValueError as e:
            return False, 0, "invalid JSON: %s" % e
    if len(text.encode("utf-8")) > MAX_BYTES:
        return False, len(program), "program text exceeds 128 KiB"
    if not isinstance(program, list):
        return False, 0, "program is not a list"
    n = len(program)
    if n > MAX_INSTR:
        return False, n, "more than 4096 instructions"

    nreg = puzzle["registers"]
    limit = puzzle["limit"]
    regs = [None] * nreg
    for k, v in enumerate(puzzle["start"]):
        regs[k] = v
    remaining = set(puzzle["targets"])
    remaining.difference_update(v for v in regs if v is not None)

    for pc, ins in enumerate(program):
        if not isinstance(ins, list) or len(ins) != 4:
            return False, n, "instr %d: malformed" % pc
        op, i, j, d = ins
        if op not in OPS:
            return False, n, "instr %d: bad op %r" % (pc, op)
        for r in (i, j, d):
            if type(r) is not int or r < 0 or r >= nreg:
                return False, n, "instr %d: bad register %r" % (pc, r)
        a, b = regs[i], regs[j]
        if a is None or b is None:
            return False, n, "instr %d: read of undefined register" % pc
        if op == "+":
            v = a + b
        elif op == "-":
            if a <= b:
                return False, n, "instr %d: subtraction not positive" % pc
            v = a - b
        elif op == "*":
            v = a * b
        else:
            if a % b:
                return False, n, "instr %d: inexact division" % pc
            v = a // b
        if v < 1 or v > limit:
            return False, n, "instr %d: value %d out of range" % (pc, v)
        regs[d] = v
        remaining.discard(v)

    if remaining:
        return False, n, "%d targets never produced" % len(remaining)
    return True, n, ""


def score_file(puzzles_path, sub_path, verbose=True):
    puzzles = load_puzzles(puzzles_path)
    total, bad, seen = 0, 0, set()
    with open(sub_path, newline="") as f:
        for row in csv.DictReader(f):
            pid = row["id"]
            if pid not in puzzles:
                print("unknown id", pid)
                bad += 1
                continue
            seen.add(pid)
            ok, n, err = check_program(puzzles[pid], row["program"])
            if not ok:
                bad += 1
                if verbose:
                    print("INVALID", pid, err)
            total += n
    missing = set(puzzles) - seen
    if missing:
        print("missing ids:", len(missing))
    return total, bad + len(missing)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    total, bad = score_file(sys.argv[1], sys.argv[2])
    print("score=%d invalid=%d" % (total, bad))
    sys.exit(1 if bad else 0)

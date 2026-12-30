#!/usr/bin/env python3
"""Measure what the fix changes: upstream Python vs FIXED Python on the same corpus.

Prints the number of operations whose output changed, grouped by op type, and the first few
changed operations with their context. Only the bug-affected scenarios should differ.
"""
import os
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
CORPUS = os.path.join(ROOT, "compare", "corpus", "circuit_breaker.txt")


def run(script: str) -> list[str]:
    with open(CORPUS) as f:
        return subprocess.run([sys.executable, script], stdin=f, capture_output=True, text=True,
                              check=True).stdout.splitlines()


def main() -> int:
    ops = open(CORPUS).read().splitlines()
    before = run(os.path.join(HERE, "run_python.py"))
    after = run(os.path.join(HERE, "run_python_fixed.py"))
    assert len(before) == len(after) == len(ops), "line counts must match the corpus"
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    print(f"operations: {len(ops)}  changed by fix: {len(changed)}")
    by_op = Counter(ops[i].split(" ")[0] for i in changed)
    print("changed, by op:", dict(by_op) or "none")
    for i in changed[:5]:
        print(f"  line {i + 1}: op={ops[i]!r}  upstream={before[i]!r}  fixed={after[i]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

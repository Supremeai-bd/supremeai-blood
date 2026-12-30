#!/usr/bin/env python3
"""Measure what the rate-limit fix changes: upstream Python vs FIXED Python on the same corpus."""
import os
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "corpus", "rate_limit.txt")


def run(script: str) -> list[str]:
    with open(CORPUS) as f:
        return subprocess.run([sys.executable, os.path.join(HERE, script)], stdin=f,
                              capture_output=True, text=True, check=True).stdout.splitlines()


def main() -> int:
    ops = open(CORPUS).read().splitlines()
    before = run("run_rate_python.py")
    after = run("run_rate_fixed_python.py")
    assert len(before) == len(after) == len(ops)
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    print(f"operations: {len(ops)}  changed by fix: {len(changed)}")
    print("changed, (op, upstream -> fixed):",
          dict(Counter((ops[i].split(" ")[0], before[i].split(" ")[0], after[i].split(" ")[0]) for i in changed)))
    for i in changed[-6:]:
        print(f"  line {i + 1}: {ops[i]!r}  upstream={before[i]!r}  fixed={after[i]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

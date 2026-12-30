#!/usr/bin/env python3
"""Generate the rate-limit operation script shared by the Python and Blood ports.

Usage: python3 compare/gen_rate_corpus.py > compare/corpus/rate_limit.txt
Deterministic. The clock is mostly non-decreasing, with occasional backward steps (UB-009 territory).
"""
import random
import sys

SEED = 20261230
CONFIGS = [(10, 3, 4), (1, 1, 1), (60, 5, 3), (5, 2, 10), (3, 4, 2), (0, 1, 1), (5, 0, 1), (7, 2, 0), (30, 3, 6)]
KEYS = ["a", "b", "c", "d", "e", "f", "203.0.113.7", "key-1"]
OPS_PER_CONFIG = 800


def generate() -> list[str]:
    rng = random.Random(SEED)
    lines: list[str] = []
    now = 0
    for window, maxr, maxk in CONFIGS:
        lines.append(f"cfg {window} {maxr} {maxk}")
        for _ in range(OPS_PER_CONFIG):
            step = rng.choice([0, 0, 0, 1, 1, 2, 3, 5, 7, 10, 15])
            if rng.random() < 0.03:
                step = -rng.randint(1, 4)
            now = max(0, now + step)
            lines.append(f"check {now} {rng.choice(KEYS)}")
    # UB-008 flood scenario: a victim at its limit, then new keys fill the map.
    lines += ["cfg 60 1 2", "check 0 victim", "check 1 victim", "check 2 atk1", "check 3 atk2", "check 4 victim"]
    # UB-011: max_keys zero, then a check.
    lines += ["cfg 5 1 0", "check 0 a"]
    return lines


if __name__ == "__main__":
    sys.stdout.write("\n".join(generate()) + "\n")

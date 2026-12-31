#!/usr/bin/env python3
"""Deterministic corpus for the experience_db parity harness. Run: python3 compare/gen_experience_db_corpus.py > compare/corpus/experience_db.txt

Values never contain TAB, `|`, `;`, `,` or `=` (the output joins with them), except that the context and list fields
use `,` and `=` as separators by design. Timestamps are always given (see run_experience_db_python.py).
"""
import random
import sys

SEED = 20270102
N = 400
rng = random.Random(SEED)

USERS = ["alice", "bob", "svc-gateway", "ops_1", "u-42"]
REQUESTS = [
    "deploy the api", "fix login bug", "summarize the logs", "rotate the key", "add a health check",
    "scale the worker", "write a migration", "check the cache", "list the models", "reset the queue",
]
ACTIONS = ["run_tests", "deploy", "patch", "rollback", "answer", "escalate", "scan"]
RESULTS = ["success", "failure", "success", "Success", "partial", ""]
TEXTS = ["oops", "stack trace line 3", "built in 12s", "ok", "retry later", "code v2 done"]
CODES = ["print(1)", "def f(): return 2", "SELECT 1", "x = 3 + 4", "pass"]
ITEMS = ["cache warm", "faster build", "clear error", "retry logic", "logging", "tests added", "timeouts"]
CTX_KEYS = ["lang", "region", "tier", "model", "trace"]
CTX_VALS = ["py", "bn", "free", "pro", "x1", "eu"]


def opt_text():
    return "~" if rng.random() < 0.45 else rng.choice(TEXTS)


def items(pool, lo, hi):
    k = rng.randint(lo, hi)
    if k == 0:
        return "-"
    return ",".join(rng.sample(pool, k))


def context():
    k = rng.randint(0, 3)
    if k == 0:
        return "-"
    keys = rng.sample(CTX_KEYS, k)
    return ",".join(f"{key}={rng.choice(CTX_VALS)}" for key in keys)


def main():
    ops = ["new"]
    now = 1_000_000
    for _ in range(N):
        r = rng.random()
        if r < 0.10:
            now += rng.randint(1, 3600)
            ops.append(f"record\t{rng.choice(USERS)}\t{rng.choice(REQUESTS)}\t{context()}\t{rng.choice(ACTIONS)}\t"
                       f"{rng.choice(RESULTS)}\t{opt_text()}\t{opt_text()}\t{rng.choice(CODES + ['~'])}\t"
                       f"{opt_text()}\t{items(ITEMS, 0, 3)}\t{items(ITEMS, 0, 2)}\t{items(ITEMS, 0, 2)}\t"
                       f"2026-12-30T10:{(now // 60) % 60:02d}:{now % 60:02d}+00:00")
        elif r < 0.30:
            ops.append(f"record\t{rng.choice(USERS)}\t{rng.choice(REQUESTS)}\t{context()}\t{rng.choice(ACTIONS)}\t"
                       f"{rng.choice(RESULTS)}\t{opt_text()}\t{opt_text()}\t{rng.choice(CODES + ['~'])}\t"
                       f"{opt_text()}\t{items(ITEMS, 0, 3)}\t{items(ITEMS, 0, 2)}\t{items(ITEMS, 0, 2)}\t"
                       f"2026-12-30T11:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}+00:00")
        elif r < 0.45:
            ops.append(f"get\t{rng.choice([0, 1, 3, 10, 50, -1])}")
        elif r < 0.55:
            ops.append(f"find\t{rng.choice(REQUESTS)}\t{rng.choice([1, 3, 5])}")
        elif r < 0.58:
            ops.append("newdeg")
        elif r < 0.595:
            ops.append("newmem")
        elif r < 0.60:
            ops.append("new")
        else:
            ops.append(f"get\t{rng.choice([2, 5, 20])}")
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

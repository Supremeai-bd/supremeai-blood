#!/usr/bin/env python3
"""Generates the governance parity corpus to stdout (deterministic, seed 20261230).

Committed as compare/corpus/governance.txt (about 1,100 ops, stateful budgets).
Only ASCII action names, integer amounts, and valid kind names (see governance.blood).
"""
import random

SEED = 20261230
rng = random.Random(SEED)
KINDS = ["TIME", "MEMORY", "COMPUTE", "DEPENDENCY", "CRAWL", "CAPABILITY_CREATION", "RETRY", "DEPLOYMENT"]
ACTIONS = ["read", "List", "  DEPLOY ", "delete", "custom_write", "", "External_Action", "logs",
           "promotion", "trace ", "unknown_op", "secret_rotation", "x", "Restart", "archive", "get"]
RISKS = ["-", "-", "-", "SAFE", "low", "High", "critical", "medium", "bogus", "Critical", " high"]
ops: list[str] = []


def flag() -> str:
    return rng.choice(["0", "1"])


def uses() -> str:
    if rng.random() < 0.3:
        return "-"
    ks = rng.sample(KINDS, rng.randint(1, 3))
    return ",".join(f"{k}={rng.randint(-3, 70)}" for k in ks)


for i in range(1100):
    r = rng.random()
    if r < 0.30:
        ops.append("\t".join(["classify", rng.choice(ACTIONS), rng.choice(RISKS), flag(), flag()]))
    elif r < 0.60:
        ops.append("\t".join(["authorize", rng.choice(ACTIONS), rng.choice(RISKS), flag(), flag(), uses()]))
    elif r < 0.85:
        ops.append("\t".join(["use", rng.choice(KINDS), str(rng.randint(-2, 30))]))
    elif r < 0.95:
        ops.append("\t".join(["limit", rng.choice(KINDS), str(rng.randint(0, 20))]))
    else:
        ops.append("summary")

# Hand-picked cases: exhaustion, exact fit, negative amounts, default limits, explicit risk on a known name.
ops += [
    "summary",
    "use\tCOMPUTE\t1",
    "use\tCOMPUTE\t1",
    "authorize\tread\t-\t0\t0\tCOMPUTE=1",
    "authorize\tread\t-\t0\t0\tCOMPUTE=2",
    "authorize\tcustom_write\tSAFE\t0\t0\t-",
    "authorize\tcustom_write\tCRITICAL\t0\t0\t-",
    "authorize\tdeploy\tSAFE\t0\t0\t-",
    "authorize\tlogs\t-\t1\t1\t-",
    "authorize\tcustom\t-\t1\t0\t-",
    "authorize\tcustom\t-\t0\t1\t-",
    "authorize\tcustom\t-\t0\t0\t-",
    "authorize\tcustom\t-\t0\t0\tTIME=60",
    "authorize\tcustom\t-\t0\t0\tTIME=61",
    "authorize\tcustom\t-\t0\t0\tTIME=-5",
    "use\tTIME\t-5",
    "use\tRETRY\t2",
    "use\tRETRY\t1",
    "limit\tRETRY\t0",
    "use\tRETRY\t0",
    "summary",
    "classify\tread\tSAFE\t0\t0",
    "classify\tread\t-\t1\t1",
    "classify\tcustom\t-\t1\t1",
    "classify\tcustom\t-\t0\t1",
    "classify\tcustom\thigh\t0\t0",
    "classify\tcustom\t HIGH\t0\t0",
    "classify\tcustom\tbogus\t1\t0",
    "bogus",
]

for op in ops:
    print(op)

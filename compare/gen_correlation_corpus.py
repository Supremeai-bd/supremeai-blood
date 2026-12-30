#!/usr/bin/env python3
"""Generates compare/corpus/correlation.txt (deterministic, seed 20261230).

The script starts with `cur` (binds the first context from the injected fresh id). Values never hold
`=`, `|` or TAB. Each `new`/`bind` line always carries request_id. Unknown keys produce `err` on both sides.
"""
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

FIELDS = ["task_id", "job_id", "deployment_id", "resource_id", "capability_id", "audit_id",
          "user_id", "tenant_id"]
VALUES = ["t-1", "job_9", "dep-a", "res.x", "cap", "aud-7", "user", "tenant-z", "", "x y", "ü-é",
          "0"]
RIDS = ["req-a", "rid-2", "r", "ক্রম", "x" * 40]
FRESH = ["0123456789abcdef", "fedcba9876543210", "0000000000000000"]

ops.append("cur\t" + rng.choice(FRESH))


def rand_fields(allow_unknown: bool, with_rid: bool) -> list[str]:
    out = []
    if with_rid:
        out.append(f"request_id={rng.choice(RIDS)}")
    keys = FIELDS + (["bogus"] if allow_unknown else [])
    for _ in range(rng.randint(0, 5)):
        out.append(f"{rng.choice(keys)}={rng.choice(VALUES)}")
    return out


for _ in range(900):
    r = rng.random()
    if r < 0.12:
        ops.append("\t".join(["new"] + rand_fields(False, True)))
    elif r < 0.22:
        ops.append("\t".join(["bind"] + rand_fields(False, True)))
    elif r < 0.30:
        ops.append("\t".join(["child"] + rand_fields(rng.random() < 0.15, False)))
    elif r < 0.40:
        ops.append("\t".join(["new"] + rand_fields(True, True)))
    elif r < 0.45:
        ops.append("\t".join(["bind"] + rand_fields(True, True)))
    elif r < 0.55:
        ops.append("cur\t" + rng.choice(FRESH))
    elif r < 0.75:
        ops.append("headers")
    else:
        ops.append("dump")

# Edge cases: empty values stay Some(""), and headers drop them except the audit id.
ops += [
    "new\trequest_id=e",
    "child\ttask_id=\taudit_id=",
    "headers",
    "child\trequest_id=",
    "headers",
    "dump",
    "child\trequest_id=z\trequest_id=y",
    "child\tbogus=1",
    "child\trequest_id=ok\tuser_id=u",
    "bind\trequest_id=b\tuser_id=u",
    "dump",
]

for op in ops:
    print(op)

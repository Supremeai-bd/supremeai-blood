#!/usr/bin/env python3
"""Generates compare/corpus/resource_registry.txt (committed, deterministic, seed 20261230).

Each scenario starts with `reset` (empties the table; adapter registrations persist).
Scenarios: adapter registrations (full, base, boom, missing, noimport), then registrations (valid, invalid enum,
duplicate ids), gets, lists with filters and limits (including negative), state and link updates, and control
calls over the generic operations. created_at values are unique within a scenario, because SQLite's
ORDER BY created_at DESC leaves ties unspecified.

Control payloads are restricted to the keys each operation accepts; calls that upstream rejects with a Python
TypeError on argument binding (for example rollback without deployment_id) are not generated.
"""
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(20261230)

PROVIDERS = ["render", "github", "kaggle", "supabase", "firebase", "redis", "ci", "custom"]
STATES = ["REGISTERED", "HEALTHY", "DEGRADED", "CRITICAL", "UNKNOWN", "MAINTENANCE", "OFFLINE"]
BAD_PROVIDERS = ["bogus", "RENDER"]
BAD_STATES = ["healthy", "DOWN"]
TYPES = ["web_service", "worker", "db"]
ENVS = ["production", "staging"]
OWNERS = ["system", "mcp"]
TENANTS = ["-", "t1", "t2"]
RIDS = ["r1", "r2", "r3", "r4", "r5", "c1", "c2", "c3", "zz"]
FIXED = [("c1", "github"), ("c2", "ci"), ("c3", "render")]  # one resource per adapter kind, in every scenario
ADAPTERS = {"render": "full", "github": "base", "ci": "boom", "redis": "missing", "kaggle": "noimport"}
CONTROL_OPS = ["restart", "deploy", "rollback", "get_health", "list_resources", "get_resource", "get_metrics",
               "get_logs", "get_deployment", "resource", "bogus", ""]

ops = []
for prov, kind in ADAPTERS.items():
    ops.append(f"adapter\t{prov}\t{kind}")

clock = [0]


def stamp():
    clock[0] += 1
    return f"2026-01-01T00:{clock[0] // 60:02d}:{clock[0] % 60:02d}+00:00"


for scenario in range(30):
    ops_s = ["reset"]  # empty the resource table (the store is shared across scenarios)
    for rid, prov in FIXED:
        ops_s.append(f"reg\t{rid}\t{rid}\t{prov}\tweb_service\tproduction\t-\t-\t-\tREGISTERED\tsystem\t-\t{stamp()}\t{stamp()}")
    for _ in range(rng.randint(3, 8)):
        rid = rng.choice(RIDS[:5])  # random registrations use r1..r5; c1..c3 are fixed
        prov = rng.choice(PROVIDERS + ([rng.choice(BAD_PROVIDERS)] if rng.random() < 0.08 else []))
        state = rng.choice(STATES + ([rng.choice(BAD_STATES)] if rng.random() < 0.08 else []))
        created = stamp()
        fields = [
            rid, f"name-{rid}", prov, rng.choice(TYPES), rng.choice(ENVS),
            rng.choice(["-", "owner/repo"]), rng.choice(["-", "d1", "d2"]), rng.choice(["-", "us"]),
            state, rng.choice(OWNERS), rng.choice(TENANTS), created, created,
        ]
        ops_s.append("reg\t" + "\t".join(fields))
    for _ in range(rng.randint(1, 3)):
        ops_s.append(f"get\t{rng.choice(RIDS)}")
    for _ in range(3):
        filt = []
        if rng.random() < 0.4:
            filt.append("provider=" + rng.choice(PROVIDERS))
        if rng.random() < 0.3:
            filt.append("state=" + rng.choice(STATES))
        if rng.random() < 0.3:
            filt.append("environment=" + rng.choice(ENVS))
        if rng.random() < 0.3:
            filt.append("owner=" + rng.choice(OWNERS))
        if rng.random() < 0.3:
            filt.append("tenant_id=" + rng.choice(["t1", "t2"]))
        filt.append("limit=" + rng.choice(["0", "1", "2", "5", "200", "-1"]))
        ops_s.append("list\t" + "\t".join(filt))
    for _ in range(rng.randint(1, 3)):
        if rng.random() < 0.5:
            ops_s.append(f"state\t{rng.choice(RIDS)}\t{rng.choice(STATES)}\t{stamp()}")
        else:
            ops_s.append(f"link\t{rng.choice(RIDS)}\t{rng.choice(['d1', 'd2', 'd3'])}\t{stamp()}")
    for _ in range(rng.randint(5, 9)):
        rid = rng.choice(RIDS)
        op = rng.choice(CONTROL_OPS)
        if rng.random() < 0.8:
            rid = rng.choice(["c1", "c2", "c3"])
        if op == "deploy":
            payload = rng.choice(["", "\tcommit_sha=abc123"])
        elif op == "rollback":
            payload = "\tdeployment_id=d1"  # required by upstream; without it the call is a TypeError
        else:
            payload = ""
        ops_s.append(f"control\t{rid}\t{op}{payload}")
    ops.extend(ops_s)

ops.append("bogus")
with open(os.path.join(HERE, "corpus", "resource_registry.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops")

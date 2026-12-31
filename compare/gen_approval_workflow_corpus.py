#!/usr/bin/env python3
"""Generates compare/corpus/approval_workflow.txt (committed, deterministic, seed 20261230).

Each scenario starts with `reset` (empties both tables). Then a mix of:
- `now` ops (the clock only moves forward; decisions and cooldowns depend on it),
- `prop` ops (dedup reuse, cooldown suppression, duplicate ids, expired and unexpired proposals, enum errors),
- `decide` ops (valid decisions, a double decision, unknown ids, expired proposals, and the unvalidated states),
- `execute`, `get`, `pending` (filters, priority order, limits including negative), `decisions`, `requires`.

Timestamps are canonical UTC ISO strings. created_at values are globally unique (the ordering of pending
proposals breaks ties by created_at; upstream leaves exact ties unspecified). Decision times are unique too.
"""
import os
import random
from datetime import datetime, timedelta, UTC

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(20261230)

KINDS = ["NEW_SOURCE", "NEW_CAPABILITY", "CAPABILITY_PROMOTION", "CAPABILITY_ARCHIVE", "DEPLOYMENT",
         "DB_MIGRATION", "SECRET_ROTATION", "HIGH_RISK_ACTION", "LEARNING_PROPOSAL"]
PRIOS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
RISKS = ["low", "medium", "high", "critical", "Production", "destructive", "privileged", "none"]
DEDUPS = ["k1", "k2", "k3", "-"]
TENANTS = ["-", "t1", "t2"]
DECISIONS = ["APPROVED", "REJECTED", "DEFERRED", "APPROVED", "REJECTED"]
ODD_DECISIONS = ["EXECUTED", "PENDING", "EXPIRED"]
BASE = datetime(2026, 1, 1, tzinfo=UTC)
uniq = [0]
ops = []


def iso(dt):
    return dt.isoformat()


def fresh_created():
    uniq[0] += 1
    return iso(BASE + timedelta(seconds=uniq[0]))


ops.append("reset")
for scenario in range(40):
    clock = BASE + timedelta(hours=scenario * 30)  # distinct base per scenario; the clock still moves forward
    ops.append("reset")
    ops.append(f"now\t{iso(clock)}")
    ids = [f"p{scenario}_{n}" for n in range(5)]
    stored = []  # ids that were submitted in this scenario (decisions mostly target them)
    decided_dedup = []
    for _ in range(rng.randint(22, 34)):
        r = rng.random()
        if decided_dedup and r < 0.08:
            # a proposal reusing a dedup key that was just decided: exercises the cooldown
            clock = clock + timedelta(seconds=rng.choice([60, 1800]))
            ops.append(f"now\t{iso(clock)}")
            pid = f"p{scenario}_c{uniq[0]}"
            ops.append("\t".join([
                "prop", pid, rng.choice(KINDS), rng.choice(PRIOS), rng.choice(RISKS),
                rng.choice(decided_dedup), "-", fresh_created(), iso(clock + timedelta(hours=24)), "title",
            ]))
            stored.append(pid)
        elif r < 0.22:
            pid = rng.choice(ids)
            if rng.random() < 0.05:
                pid = ids[0]  # often a duplicate id
            prio = rng.choice(PRIOS) if rng.random() > 0.05 else "URGENT"
            expires = clock + timedelta(seconds=rng.choice([-600, 600, 1800, 86400]))
            dedup = rng.choice(DEDUPS)
            ops.append("\t".join([
                "prop", pid, rng.choice(KINDS), prio, rng.choice(RISKS), dedup,
                rng.choice(TENANTS), fresh_created(), iso(expires), "title",
            ]))
            stored.append(pid)
        elif r < 0.30:
            clock = clock + timedelta(seconds=rng.choice([60, 1200, 3000, 3600, 4000, 7200]))
            ops.append(f"now\t{iso(clock)}")
        elif r < 0.45:
            pid = rng.choice(stored) if stored and rng.random() < 0.8 else rng.choice(ids)
            dec = rng.choice(DECISIONS) if rng.random() > 0.08 else rng.choice(ODD_DECISIONS)
            if rng.random() > 0.97:
                dec = "MAYBE"  # not a state name: the driver answers err
            clock = clock + timedelta(seconds=rng.choice([1, 30, 300]))
            ops.append(f"now\t{iso(clock)}")
            reason = rng.choice(["ok", "-"])
            scope = rng.choice(["-", "scope-a"])
            ops.append(f"decide\t{pid}\t{dec}\tadmin\t{reason}\t{scope}")
            if dec in ("APPROVED", "REJECTED", "DEFERRED") and rng.random() < 0.5:
                decided_dedup.append(rng.choice(["k1", "k2", "k3"]))
        elif r < 0.52:
            ops.append(f"execute\t{rng.choice(stored) if stored else rng.choice(ids)}\tbot")
        elif r < 0.60:
            ops.append(f"get\t{rng.choice(ids)}")
        elif r < 0.75:
            filt = []
            if rng.random() < 0.3:
                filt.append("kind=" + rng.choice(KINDS))
            if rng.random() < 0.4:
                filt.append("priority=" + rng.choice(PRIOS))
            if rng.random() < 0.3:
                filt.append("tenant_id=" + rng.choice(["t1", "t2"]))
            filt.append("limit=" + rng.choice(["0", "1", "3", "50", "-1"]))
            ops.append("pending\t" + "\t".join(filt))
        elif r < 0.85:
            filt = []
            if rng.random() < 0.4:
                filt.append("dedup_key=" + rng.choice(["k1", "k2", "k3"]))
            if rng.random() < 0.3:
                filt.append("proposal_id=" + rng.choice(ids))
            filt.append("limit=" + rng.choice(["1", "5", "100"]))
            ops.append("decisions\t" + "\t".join(filt))
        else:
            ops.append(f"requires\t{rng.choice(RISKS)}\t{rng.choice(KINDS)}")
ops.append("bogus")

with open(os.path.join(HERE, "corpus", "approval_workflow.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops")

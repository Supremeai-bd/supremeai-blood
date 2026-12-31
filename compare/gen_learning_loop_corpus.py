#!/usr/bin/env python3
"""Deterministic operation script for the learning_loop parity corpus (seed 20261230).

Writes compare/corpus/learning_loop.txt. Every write op is preceded by a fresh `now`, so all stored
timestamps are unique within a scenario and list order is defined (no SQL tie-breaking).
"""
import os
import random
from datetime import datetime, timedelta, timezone

SEED = 20261230
rng = random.Random(SEED)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "corpus", "learning_loop.txt")

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)
clock = {"t": 0}
ops = []

KINDS = ["repeated_request", "failed_task", "manual_workaround", "incident", "new_api", "new_repo",
         "new_standard", "perf_gap", "resource_limit"]
PRIOS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
USERS = ["u1", "u2", "-"]
LEVELS = ["high", "medium", "low", "experimental", "unknown"]
STAGES = ["DISCOVERY", "SOURCE_CHECK", "POLICY_GATE", "RESEARCH", "KNOWLEDGE_RECORDED", "GAP_SIGNAL",
          "CAPABILITY_OPPORTUNITY", "PRACTICALITY_ANALYSIS", "PROPOSAL", "AWAITING_APPROVAL", "BUILDING",
          "VALIDATING", "REGISTERED", "REUSED", "REJECTED", "ARCHIVED"]
BAD = ["BOGUS", "gap_signal", "archived"]


def iso(t):
    return (BASE + timedelta(seconds=t)).isoformat()


def tick():
    clock["t"] += rng.randint(1, 30)
    ops.append(f"now\t{iso(clock['t'])}")
    return iso(clock["t"])


def pick_opt(seq, p_none=0.3):
    return "-" if rng.random() < p_none else rng.choice(seq)


ops.append("reset")
sig_ids = []
opp_ids = []
counter = {"s": 0, "o": 0}
for scenario in range(40):
    ops.append("reset")
    sig_ids.clear()
    opp_ids.clear()
    clock["t"] = scenario * 1000
    ops.append(f"now\t{iso(clock['t'])}")
    for _ in range(rng.randint(18, 30)):
        r = rng.random()
        if r < 0.22:
            # signal (sometimes a duplicate id)
            if sig_ids and rng.random() < 0.12:
                sid = rng.choice(sig_ids)
            else:
                counter["s"] += 1
                sid = f"s{scenario}_{counter['s']}"
            det = tick()
            ops.append("\t".join([
                "sig", sid, rng.choice(KINDS), rng.choice(["d one", "repeated ask", "timeout x"]),
                rng.choice(USERS), pick_opt(["cap-a", "cap-b"]), pick_opt(["https://ex.test/a"]),
                rng.choice(PRIOS), det, pick_opt(["pc-1", "pc-2"]),
            ]))
            if sid not in sig_ids:
                sig_ids.append(sid)
        elif r < 0.42:
            # opportunity (sometimes a duplicate id; sometimes an invalid stage, which is refused)
            if opp_ids and rng.random() < 0.1:
                oid = rng.choice(opp_ids)
            else:
                counter["o"] += 1
                oid = f"o{scenario}_{counter['o']}"
            stamp = tick()
            stage = rng.choice(STAGES) if rng.random() > 0.04 else rng.choice(BAD)
            ops.append("\t".join([
                "opp", oid, rng.choice(["need x", "faster y", "api z"]),
                pick_opt(sig_ids) if sig_ids else "-", pick_opt(["https://ex.test/o"]),
                rng.choice(LEVELS), rng.choice(LEVELS), rng.choice(LEVELS), rng.choice(LEVELS),
                rng.choice(["low", "medium", "high"]), pick_opt(["cap-a", "cap-b"]),
                pick_opt(["p-1", "p-2"]), stage, stamp, stamp,
            ]))
            if oid not in opp_ids and stage not in BAD:
                opp_ids.append(oid)
        elif r < 0.7:
            # stage change: known opportunity mostly, unknown id sometimes, invalid stage rarely
            oid = rng.choice(opp_ids) if opp_ids and rng.random() < 0.9 else "zz"
            tick()
            to = rng.choice(STAGES) if rng.random() > 0.05 else rng.choice(BAD)
            ops.append("\t".join(["stage", oid, to, pick_opt(["p-1", "p-2"])]))
        elif r < 0.8:
            oid = rng.choice(opp_ids) if opp_ids and rng.random() < 0.8 else "zz"
            ops.append(f"get\t{oid}")
        elif r < 0.9:
            ops.append(f"lsig\t{rng.choice([0, 1, 2, 5, 50, -1])}\t{rng.choice(USERS)}")
        else:
            ops.append("\t".join([
                "lopp", rng.choice(["-"] + STAGES[:6] + ["REUSED", "ARCHIVED"]),
                str(rng.choice([0, 1, 3, 50, -1])), rng.choice(["0", "1"]),
            ]))

with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops to {OUT}")

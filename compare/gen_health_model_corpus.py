#!/usr/bin/env python3
"""Generates compare/corpus/health_model.txt (committed, deterministic, seed 20261230).

Scenarios: reset, snapshots (upserts, ties, None memory, legacy and unknown statuses), then queries:
composite, consumers with several limits (including negative), regress with several baselines and tolerances
(including a zero baseline).

Precision gate (see the header of health_model.blood): upstream decides memory thresholds and ratios with binary
floats; the port uses exact integers. For each regress query the generator evaluates both the float expressions
(as upstream writes them) and the exact integer model. Queries where they differ are written to
compare/corpus/health_model_precision.txt and are NOT part of the CI corpus.
"""
import os
import random
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(20261230)

NORM = [
    "healthy", "degraded", "unhealthy", "maintenance", "unknown",
    "HEALTHY", "DEGRADED", "UNHEALTHY", "MAINTENANCE", "UNKNOWN",
    "WARNING", "CRITICAL", "ready", "not_ready", "ok", "up", "pass",
    "down", "fail", "error", "unreachable", "not_configured", "",
    "Healthy", "HeAlThY", "Warning", "Ready", "  down  ", " ok", "healthy ", "  ", "bogus", "maybe", "critical!",
]
SNAP_STATUS = ["healthy", "HEALTHY", "degraded", "WARNING", "CRITICAL", "unhealthy", "unknown", "maintenance",
               "ready", "not_ready", "down", "up", "bogus"]
MEMS = [None, 0, 250, 500, 750, 1000, 1200, 1500, 2000, 2400, 2500, 3000, 4000, 1234]
LIMITS = ["0", "1", "2", "3", "10", "-1", "-2", "-5"]
BASES = ["0", "500", "750", "1000", "2000", "2500", "4000"]
TOLS = ["0", "100", "120", "150", "200"]


def exact_regress(snaps, base_m, tol_p):
    """Integer model: cur > base*tol <=> cur*100 > base*tol_p; ratio = half-even(cur*100/base)."""
    res = []
    for rid, mem in snaps:
        if not mem:
            continue
        if base_m == 0:
            return ("exception", None)
        if mem * 100 > base_m * tol_p:
            res.append((rid, mem, round(Fraction(mem * 100, base_m))))
    return ("ok", res)


def float_regress(snaps, base_m, tol_p):
    """The same decisions with the upstream float expressions (health_model.detect_memory_regression)."""
    res = []
    base_f = base_m / 1000
    tol_f = tol_p / 100
    for rid, mem in snaps:
        if not mem:
            continue
        cur_f = mem / 1000
        if base_f == 0:
            return ("exception", None)  # cur > 0 and 0 * tol == 0: the division runs
        if cur_f > base_f * tol_f:
            ratio = round(cur_f / base_f, 2)
            res.append((rid, mem, round(ratio * 100)))
    return ("ok", res)


ops = [f"norm\t{s}" for s in NORM]
precision = []

for scenario in range(40):
    state = {}  # rid -> mem (None or int), dict order = upstream insertion order
    scen = ["reset"]
    for _ in range(rng.randint(1, 6)):
        rid = f"r{rng.randint(1, 6)}"
        st = rng.choice(SNAP_STATUS)
        mem = rng.choice(MEMS)
        scen.append(f"snap\t{rid}\t{st}\t{'-' if mem is None else mem}")
        if st != "bogus":  # the rejected status leaves state unchanged
            state[rid] = mem
    if scenario % 4 == 0:
        scen.append("snap\tzz\tbogus\t100")
    scen.append("composite")
    for lim in rng.sample(LIMITS, 4):
        scen.append(f"consumers\t{lim}")
    snaps = list(state.items())
    for base in rng.sample(BASES, 3):
        for tol in rng.sample(TOLS, 2):
            line = f"regress\t{base}\t{tol}"
            if exact_regress(snaps, int(base), int(tol)) == float_regress(snaps, int(base), int(tol)):
                scen.append(line)
            else:
                precision.append(line)
    ops.extend(scen)

ops.append("bogus")
with open(os.path.join(HERE, "corpus", "health_model.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")
with open(os.path.join(HERE, "corpus", "health_model_precision.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(precision) + "\n")
print(f"wrote {len(ops)} ops; precision-gated regress queries: {len(precision)}")

#!/usr/bin/env python3
"""Generates compare/corpus/model_horizon.txt (deterministic, seed 20261230).

Dates: every boundary (cutoff, freeze, retired_on, each -1/0/+1 day), leap-day cases,
random dates over 2024-2027, and invalid dates that both sides must reject.
"""
import os
import random
import sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from gateway_pkg import model_horizon as mh  # noqa: E402

rng = random.Random(20261230)
reg = mh.ModelHorizonRegistry()
models = [m.model_id for m in reg.all()] + ["unknown/model"]

dates: list[str] = []
for m in reg.all():
    for base in (m.official_cutoff, m.training_freeze, m.retired_on):
        if base is None:
            continue
        for delta in (-1, 0, 1):
            dates.append((base + timedelta(days=delta)).isoformat())
start, end = date(2024, 1, 1), date(2027, 12, 31)
span = (end - start).days
for _ in range(60):
    dates.append((start + timedelta(days=rng.randint(0, span))).isoformat())
dates += ["2024-02-29", "2000-02-29", "2100-02-29", "2025-02-29", "2026-13-01", "2026-00-10",
          "2026-04-31", "2026-1-01", "0000-01-01", "garbage", "2026/01/01", "2026-01-01x"]

ops: list[str] = []
for d in dates:
    for mid in models:
        ops.append(f"intercept {mid} {d}")
        ops.append(f"days {mid} {d}")
        ops.append(f"stale {mid} {d}")
for mid in models:
    ops.append(f"get {mid}")

out = os.path.join(HERE, "corpus", "model_horizon.txt")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")
print(f"wrote {out}: {len(ops)} ops, {len(dates)} dates")

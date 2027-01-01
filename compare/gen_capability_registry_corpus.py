#!/usr/bin/env python3
"""Generates compare/corpus/capability_registry.txt (committed, deterministic).

Every (from, to) lifecycle pair gets its own capability, so legal and illegal transitions are checked
independently of earlier ops. Then: promote and archive per state, delete per state, signature dedup,
tenant values, invalid enum names, unknown ids, and a few full lifecycle chains.
Format: see compare/run_capability_registry_python.py and capability_registry_harness.blood.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
STATES = [
    "IDEA", "DISCOVERED", "PROPOSED", "APPROVAL_PENDING", "APPROVED", "BUILDING",
    "VALIDATING", "ACTIVE", "MEASURED", "DEPRECATED", "ARCHIVED", "BLOCKED",
]
TIERS = ["HOT", "WARM", "COLD"]
T0 = "2026-01-01T00:00:00+00:00"


def ts(i: int) -> str:
    return f"2026-02-{i:02d}T10:00:00+00:00"


ops: list[str] = []
clock = [1]


def now() -> str:
    clock[0] += 1
    return ts(clock[0] % 28 + 1)


def reg(cid, sig, state, tier="WARM", tenant="-"):
    ops.append("\t".join(["reg", cid, sig, state, tier, tenant, T0]))


# 1. every (from, to) transition on its own capability
for i, s in enumerate(STATES):
    for j, t in enumerate(STATES):
        cid = f"tr{i:02d}{j:02d}"
        reg(cid, f"sig.tr.{i}.{j}", s)
        ops.append(f"trans\t{cid}\t{t}\t{now()}")
        ops.append(f"get\t{cid}")

# 2. promote and archive per starting state
for i, s in enumerate(STATES):
    for tier in TIERS:
        cid = f"pr{i:02d}{TIERS.index(tier)}"
        reg(cid, f"sig.pr.{i}.{tier}", s, tier)
        ops.append(f"promote\t{cid}\t{now()}")
        ops.append(f"get\t{cid}")
    cid = f"ar{i:02d}"
    reg(cid, f"sig.ar.{i}", s)
    ops.append(f"archive\t{cid}\t{now()}")
    ops.append(f"get\t{cid}")

# 3. delete per starting state (only ARCHIVED may be deleted)
for i, s in enumerate(STATES):
    cid = f"dl{i:02d}"
    reg(cid, f"sig.dl.{i}", s)
    ops.append(f"delete\t{cid}")
    ops.append(f"get\t{cid}")
    ops.append(f"delete\t{cid}")

# 4. signature dedup: duplicate signature rejected, lookup returns the first owner
reg("dup1", "sig.shared", "IDEA")
reg("dup2", "sig.shared", "ACTIVE")
ops.append("sig\tsig.shared")
ops.append("sig\tsig.missing")
ops.append("get\tdup2")

# 5. duplicate capability id rejected; invalid enum names rejected
reg("dupid", "sig.dupid.a", "IDEA")
reg("dupid", "sig.dupid.b", "IDEA")
reg("badstate", "sig.bad.state", "idea")
reg("badstate2", "sig.bad.state2", "BOGUS")
reg("badtier", "sig.bad.tier", "IDEA", tier="HOTTEST")
ops.append("get\tbadstate")
ops.append("get\tbadtier")

# 6. unknown ids
ops.append(f"trans\tnope\tPROPOSED\t{now()}")
ops.append(f"promote\tnope\t{now()}")
ops.append(f"archive\tnope\t{now()}")
ops.append("delete\tnope")
ops.append("get\tnope")
ops.append("sig\tnope")

# 7. tenant values and a bad target name
reg("tn1", "sig.tn.1", "MEASURED", "HOT", "tenant-a")
reg("tn2", "sig.tn.2", "IDEA", "COLD", "-")
ops.append(f"promote\ttn1\t{now()}")
ops.append("get\ttn1")
ops.append("get\ttn2")
ops.append(f"trans\ttn2\tBOGUS\t{now()}")

# 8. full lifecycle chains, including a re-activation from ARCHIVED back to IDEA
chain = ["IDEA", "PROPOSED", "APPROVAL_PENDING", "APPROVED", "BUILDING", "VALIDATING", "ACTIVE", "MEASURED"]
reg("ch1", "sig.ch.1", "IDEA")
for t in chain[1:]:
    ops.append(f"trans\tch1\t{t}\t{now()}")
ops.append(f"promote\tch1\t{now()}")
ops.append(f"trans\tch1\tDEPRECATED\t{now()}")
ops.append(f"archive\tch1\t{now()}")
ops.append(f"trans\tch1\tIDEA\t{now()}")
ops.append("get\tch1")
ops.append("delete\tch1")

# 9. blocked path with recovery
reg("bl1", "sig.bl.1", "APPROVED")
ops.append(f"trans\tbl1\tBLOCKED\t{now()}")
ops.append(f"trans\tbl1\tPROPOSED\t{now()}")
ops.append(f"trans\tbl1\tARCHIVED\t{now()}")
ops.append(f"trans\tbl1\tIDEA\t{now()}")
ops.append("get\tbl1")

# --- list section: a fresh table, unique created_at per row (ORDER BY created_at DESC has no ties), category/owner set.
import random as _random

_rng = _random.Random(20270103)
LIST_CATS = ["tool", "agent", "workflow"]
LIST_OWNERS = ["sys", "u1", "u2"]
ops.append("new")
for i in range(36):
    cid = f"L{i:02d}"
    st = STATES[i % len(STATES)]
    tr = TIERS[i % len(TIERS)]
    tenant = ["-", "tnA", "tnB"][i % 3]
    created = f"2026-03-{1 + i // 12:02d}T10:{i:02d}:00+00:00"
    ops.append("\t".join(["regx", cid, f"lsig.{i:02d}", st, tr, tenant, created, LIST_CATS[i % 3], LIST_OWNERS[i % 3]]))
for i in range(0, 36, 5):
    ops.append(f"trans\tL{i:02d}\tPROPOSED\t2026-04-01T00:00:{i:02d}+00:00")
ops.append("regx\tL00\tlsig.dup\tIDEA\tWARM\t-\t2026-03-09T00:00:00+00:00\ttool\tsys")  # duplicate id -> err
ops.append("regx\tLX1\tlsig.00\tIDEA\tWARM\t-\t2026-03-09T00:00:01+00:00\ttool\tsys")  # duplicate signature -> err
for _ in range(90):
    def _pick(values):
        return "~" if _rng.random() < 0.6 else _rng.choice(values)

    st = _pick(STATES)
    cat = _pick(LIST_CATS)
    tier = _pick(TIERS)
    owner = _pick(LIST_OWNERS)
    tenant = _pick(["tnA", "tnB"])
    limit = _rng.choice([-1, 0, 1, 3, 10, 50])
    ops.append("\t".join(["list", st, cat, tier, owner, tenant, str(limit)]))

# --- metrics section: usage (record_usage) and search (search_for_requirement) on a fresh table.
# Inputs are ASCII and contain no LIKE wildcards (% and _), see UB-157. Equal (usage_count, quality_score) pairs
# would make SQLite's order unspecified; the driver reports any such tie on stderr and the corpus must stay clean.
_mrng = _random.Random(20270104)
M_STATES = ["ACTIVE", "MEASURED", "IDEA", "BLOCKED"]
M_CATS = ["tool", "agent", "workflow"]
ops.append("new")
M_IDS = [f"M{i:02d}" for i in range(24)]
for i, cid in enumerate(M_IDS):
    ops.append("\t".join(["regx", cid, f"msig.{i:02d}", M_STATES[i % 4], "WARM", "-", f"2026-05-01T10:{i:02d}:00+00:00",
                           M_CATS[i % 3], "sys"]))
ops.append("usage\tNOPE\t1\t0\t2026-05-02T00:00:00+00:00")  # unknown id -> err
M_DELTAS = [-200, 0, 50, 100, 300, 600, 1000]
M_REQS = ["m0", "m1", "purpose", "name-m2", "tool", "ZZZ", "agent", "m"]
for k in range(260):
    if _mrng.random() < 0.55:
        cid = _mrng.choice(M_IDS + ["NOPE"]) if _mrng.random() < 0.05 else _mrng.choice(M_IDS)
        succ = _mrng.choice(["0", "1"])
        delta = _mrng.choice(M_DELTAS)
        ops.append("\t".join(["usage", cid, succ, str(delta), f"2026-05-02T{k // 60 % 24:02d}:{k % 60:02d}:00+00:00"]))
    else:
        req = _mrng.choice(M_REQS)
        sig_hint = _mrng.choice(["~", "~", "msig.", "MSIG.0", "msig.1"])
        cat = _mrng.choice(["~", "~"] + M_CATS)
        limit = _mrng.choice([-1, 0, 1, 2, 5, 10])
        ops.append("\t".join(["search", req, sig_hint, cat, str(limit)]))

with open(os.path.join(HERE, "corpus", "capability_registry.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops")

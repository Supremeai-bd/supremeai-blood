#!/usr/bin/env python3
"""Generates compare/corpus/mcp_skeleton.txt (committed, deterministic).

Covers the slice: the manifest, every ACT operation (each raises TypeError upstream, UB-016), the two pure
analyze handlers with and without arguments, unknown and near-miss names, and a non-call line.
Registry section: get_capabilities, find_capability and detect_capability_gap on a seeded capability registry.
Every seeded capability gets a distinct usage_count, so the search order has no ties (UB-158 does not apply).
An empty `category=` is not generated: upstream filters on '' there, and the port treats '' as no filter.
The other OBSERVE and ANALYZE handlers need the resource, deployment, health and task registries (out of slice).
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ACT = [
    "create_capability", "activate_capability", "archive_capability", "restart", "deploy",
    "rollback", "trigger_job", "trigger_kaggle", "create_github_pr",
]
UNKNOWN = ["", "delete_everything", "FORECAST_CAPABILITY", "forecast", "get_health ", "manifest", "correlate"]
ARG_SETS = [
    [],
    ["scope=global"],
    ["scope=team", "scope_value=t1", "actor=mcp"],
    ["resource_id=r1", "repository=owner/repo", "deployment_id=d1"],
]

ops = ["manifest"]
for name in ACT:
    for args in ARG_SETS:
        ops.append("\t".join(["call", name] + args))
for args in [[], ["signal=gpu"], ["signal="], ["signal=gpu", "limit=5"], ["limit=5", "signal=cpu"]]:
    ops.append("\t".join(["call", "forecast_capability"] + args))
for args in [[], ["error_ref=E1"], ["error_ref="], ["error_ref=E2", "level=warn"]]:
    ops.append("\t".join(["call", "correlate_error"] + args))
for name in UNKNOWN:
    ops.append("\t".join(["call", name, "signal=x"]))
ops.append("bogus")
ops.append("manifest")

# --- registry section: seeded capability registry (unique usage counts, unique created_at)
SEED = [
    ("C01", "msig.a.01", "ACTIVE", "tool", "sys"),
    ("C02", "msig.a.02", "MEASURED", "agent", "u1"),
    ("C03", "msig.b.03", "IDEA", "tool", "u1"),
    ("C04", "msig.b.04", "ACTIVE", "workflow", "u2"),
    ("C05", "msig.c.05", "BLOCKED", "tool", "sys"),
    ("C06", "msig.c.06", "MEASURED", "tool", "u2"),
    ("C07", "msig.d.07", "ACTIVE", "agent", "u1"),
    ("C08", "msig.d.08", "DEPRECATED", "tool", "sys"),
]
ops.append("new")
for i, (cid, sig, st, cat, owner) in enumerate(SEED):
    ops.append("\t".join(["regx", cid, sig, st, "WARM", "-", f"2026-07-01T10:{i + 1:02d}:00+00:00", cat, owner]))
for i, (cid, _sig, _st, _cat, _owner) in enumerate(SEED):
    for j in range(i + 1):  # capability i+1 gets i+1 uses
        succ = "0" if j % 3 == 0 else "1"
        delta = [0, 100, -50, 600][j % 4]
        ops.append("\t".join(["usage", cid, succ, str(delta), f"2026-07-02T{i:02d}:{j:02d}:00+00:00"]))
GET_ARGS = [[], ["state=ACTIVE"], ["state="], ["state=MEASURED", "limit=1"], ["category=tool"],
            ["category=tool", "state=IDEA"], ["limit=3"], ["limit=-1"], ["limit=0"],
            ["state=BLOCKED", "category=tool"], ["state=ARCHIVED"], ["limit=2", "category=workflow"]]
FIND_ARGS = [[], ["requirement=name"], ["requirement=name", "limit=2"], ["requirement=c0"],
             ["requirement=name", "signature_hint=msig.a"], ["requirement=name", "signature_hint=MSIG.B"],
             ["requirement=name", "category_hint=agent"], ["requirement=name", "category_hint="],
             ["requirement=name", "signature_hint="], ["requirement=zzz"], ["requirement=", "limit=-1"],
             ["requirement=purpose-c0", "limit=4"], ["requirement=name", "limit=-1", "category_hint=tool"]]
GAP_ARGS = [[], ["requirement=name"], ["requirement=zzz"], ["requirement=c0"], ["requirement=purpose-c07"],
            ["requirement="]]
for args in GET_ARGS:
    ops.append("\t".join(["call", "get_capabilities"] + args))
for args in FIND_ARGS:
    ops.append("\t".join(["call", "find_capability"] + args))
for args in GAP_ARGS:
    ops.append("\t".join(["call", "detect_capability_gap"] + args))
ops.append("new")
ops.append("call\tget_capabilities")
ops.append("call\tfind_capability\trequirement=name")
ops.append("call\tdetect_capability_gap\trequirement=name")

with open(os.path.join(HERE, "corpus", "mcp_skeleton.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops")

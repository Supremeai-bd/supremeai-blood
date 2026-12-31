#!/usr/bin/env python3
"""Generates compare/corpus/mcp_skeleton.txt (committed, deterministic).

Covers the slice: the manifest, every ACT operation (each raises TypeError upstream, UB-016), the two pure
analyze handlers with and without arguments, unknown and near-miss names, and a non-call line.
OBSERVE and ANALYZE handlers that touch the registries are not generated (out of this slice).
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

with open(os.path.join(HERE, "corpus", "mcp_skeleton.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops")

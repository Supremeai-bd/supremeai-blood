#!/usr/bin/env python3
"""Generates compare/corpus/mcp_skeleton.txt (committed, deterministic).

Covers the slice: the manifest, every ACT operation (each raises TypeError upstream, UB-016), the two pure
analyze handlers with and without arguments, unknown and near-miss names, and a non-call line.
Registry section: get_capabilities, find_capability and detect_capability_gap on a seeded capability registry.
Every seeded capability gets a distinct usage_count, so the search order has no ties (UB-158 does not apply).
An empty `category=` is not generated: upstream filters on '' there, and the port treats '' as no filter.
Resource section: list_resources, get_resource and get_kaggle_quota on a seeded resource registry (real upstream
module, in-memory SQLite). `limit` must be an integer (upstream int() raises otherwise, not generated).
Deployment section: get_deployment on a seeded deployment tracker (real upstream module). Correlation and artifacts
are JSON columns (out of slice) and stay empty here.
Task section: get_task_status on a seeded task engine (real upstream module). Plan, artifacts and correlation are
JSON columns (out of slice). `capability_id` and `resource_id` are not ported in task_engine yet, so trace_dependency is out of slice.
The other OBSERVE and ANALYZE handlers need the health registry (out of slice).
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

# --- resource section: seeded resource registry (unique created_at, so the list order has no ties)
RSEED = [
    ("R01", "api-web", "render", "production", "HEALTHY", "sys", "-", "2026-08-01T10:01:00+00:00"),
    ("R02", "kg-1", "kaggle", "production", "REGISTERED", "sys", "-", "2026-08-01T10:02:00+00:00"),
    ("R03", "kg-2", "kaggle", "staging", "DEGRADED", "u1", "-", "2026-08-01T10:03:00+00:00"),
    ("R04", "ci-main", "github", "production", "HEALTHY", "u1", "t1", "2026-08-01T10:04:00+00:00"),
    ("R05", "kg-3", "kaggle", "production", "OFFLINE", "sys", "-", "2026-08-01T10:05:00+00:00"),
    ("R06", "db-x", "supabase", "staging", "UNKNOWN", "u2", "-", "2026-08-01T10:06:00+00:00"),
]
ops.append("new")
ops.append("call\tlist_resources")  # empty registry
ops.append("call\tget_kaggle_quota")
for rid, name, prov, env, st, owner, tenant, now in RSEED:
    ops.append("\t".join(["res", rid, name, prov, env, st, owner, tenant, now]))
RESOURCE_ARGS = [[], ["provider=kaggle"], ["provider=render"], ["provider=bogus"], ["environment=staging"],
                 ["provider=kaggle", "environment=production"], ["limit=2"], ["limit=-1"], ["limit=0"],
                 ["provider=kaggle", "limit=1"], ["environment="], ["provider="]]
for args in RESOURCE_ARGS:
    ops.append("\t".join(["call", "list_resources"] + args))
for args in [[], ["resource_id=R02"], ["resource_id=R04"], ["resource_id=R99"], ["resource_id="]]:
    ops.append("\t".join(["call", "get_resource"] + args))
ops.append("call\tget_kaggle_quota")
ops.append("call\tget_kaggle_quota\tlimit=1")

# --- deployment section: seeded deployment tracker (unique created time per resource, so the order has no ties)
ops.append("new")
DEP_SEED = [  # id (dep- + 16 hex), resource, repository, commit|~, environment, triggered_by, created (epoch s)
    ("dep-00000000000000a1", "R01", "owner/api", "1a2b3c", "production", "system", "100"),
    ("dep-00000000000000a2", "R01", "owner/api", "~", "staging", "u1", "200"),
    ("dep-00000000000000a3", "R02", "owner/web", "9f9f9f", "production", "system", "300"),
    ("dep-00000000000000a4", "R01", "owner/api", "4d4d4d", "production", "u2", "400"),
    ("dep-00000000000000a5", "R01", "owner/api", "~", "production", "system", "500"),
]
for row in DEP_SEED:
    ops.append("\t".join(["dep"] + list(row)))
DEP_FIN = [  # id, status, health|~, rollback|~, completed (epoch s)
    ("dep-00000000000000a1", "success", "HEALTHY", "~", "150"),
    ("dep-00000000000000a4", "failed", "DEGRADED", "ok", "450"),
    ("dep-00000000000000a3", "active", "HEALTHY", "~", "350"),
    ("dep-00000000000000zz", "success", "~", "~", "600"),  # unknown id: nothing changes
]
for row in DEP_FIN:
    ops.append("\t".join(["depfin"] + list(row)))
for args in [["resource_id=R01"], ["resource_id=R01", "limit=2"], ["resource_id=R02"], ["resource_id=R99"],
             ["resource_id="], ["resource_id=R01", "limit=-1"], ["resource_id=R01", "limit=0"], []]:
    ops.append("\t".join(["call", "get_deployment"] + args))

# --- task section: seeded task engine (unique created time, so the list order has no ties)
ops.append("new")
TASK_SEED = [  # id (task- + 16 hex), goal, owner, scope, risk, tenant|-, created (epoch s)
    ("task-00000000000000a1", "ship report", "USER", "USER_WORKSPACE", "low", "-", "100"),
    ("task-00000000000000a2", "rotate keys", "ADMIN", "ADMIN/INFRASTRUCTURE", "high", "t1", "200"),
    ("task-00000000000000a3", "sync logs", "SYSTEM", "SYSTEM/INFRASTRUCTURE", "safe", "-", "300"),
]
for row in TASK_SEED:
    ops.append("\t".join(["task"] + list(row)))
for args in [["task_id=task-00000000000000a2"], ["task_id=task-00000000000000zz"], [], ["limit=2"], ["limit=-1"],
             ["limit=0"], ["task_id="]]:
    ops.append("\t".join(["call", "get_task_status"] + args))

# --- control section: get_metrics & get_logs (adapter-backed ResourceRegistry.control)
ops.append("new")
ops.append("\t".join(["res", "R01", "api-web", "render", "production", "HEALTHY", "sys", "-", "2026-08-01T10:01:00+00:00"]))
ops.append("\t".join(["res", "R02", "db-main", "supabase", "production", "HEALTHY", "sys", "-", "2026-08-01T10:02:00+00:00"]))
ops.append("\t".join(["res", "R03", "ci-bot", "github", "staging", "DEGRADED", "u1", "-", "2026-08-01T10:03:00+00:00"]))
ops.append("\t".join(["adapter", "render", "FULL"]))
ops.append("\t".join(["adapter", "github", "UNRESOLVED"]))
for args in [[], ["resource_id=R01"], ["resource_id=R02"], ["resource_id=R03"], ["resource_id=R99"]]:
    ops.append("\t".join(["call", "get_metrics"] + args))
for args in [[], ["resource_id=R01"], ["resource_id=R01", "limit=25", "level=warn"], ["resource_id=R02"], ["resource_id=R99"]]:
    ops.append("\t".join(["call", "get_logs"] + args))

# --- health section: get_health & analyze_resource_usage (live adapter + HealthAggregator fallback)
ops.append("call\tget_health")
ops.append("call\tanalyze_resource_usage")
ops.append("call\tget_health\tresource_id=R01")  # live adapter wins
ops.append("call\tget_health\tresource_id=R02")  # no adapter, no snapshot -> null
HSNAPS = [
    ("R02", "HEALTHY", "512000", "2026-09-01T10:01:00+00:00"),
    ("R03", "WARNING", "1024000", "2026-09-01T10:02:00+00:00"),
    ("R04", "CRITICAL", "256000", "2026-09-01T10:03:00+00:00"),
    ("R05", "healthy", "-", "2026-09-01T10:04:00+00:00"),
    ("R06", "maintenance", "768000", "2026-09-01T10:05:00+00:00"),
    ("R07", "unknown", "128000", "2026-09-01T10:06:00+00:00"),
    ("R08", "healthy", "64000", "2026-09-01T10:07:00+00:00"),
    ("R02", "degraded", "900000", "2026-09-01T10:08:00+00:00"),  # newer snapshot updates R02
]
for rid, st, mm, ts in HSNAPS:
    ops.append("\t".join(["hsnap", rid, st, mm, ts]))
for args in [[], ["resource_id="], ["resource_id=R01"], ["resource_id=R02"], ["resource_id=R05"], ["resource_id=R99"]]:
    ops.append("\t".join(["call", "get_health"] + args))
ops.append("call\tanalyze_resource_usage")

# --- trace_dependency section: User -> Task -> Capability -> Resource -> Deployments
ops.append("new")
ops.append("\t".join(["regx", "C10", "sig.dep.10", "ACTIVE", "WARM", "-", "2026-07-01T10:01:00+00:00", "tool", "sys"]))
ops.append("\t".join(["res", "R10", "worker-1", "render", "production", "HEALTHY", "sys", "-", "2026-08-01T10:01:00+00:00"]))
ops.append("\t".join(["dep", "dep-00000000000000b1", "R10", "owner/w", "abc123", "production", "mcp", "100"]))
ops.append("\t".join(["dep", "dep-00000000000000b2", "R10", "owner/w", "def456", "production", "mcp", "200"]))
ops.append("\t".join(["task", "task-00000000000000b1", "full graph", "USER", "USER_WORKSPACE", "low", "-", "100"]))
ops.append("\t".join(["tasklink", "task-00000000000000b1", "C10", "R10"]))
ops.append("\t".join(["task", "task-00000000000000b2", "dangling links", "ADMIN", "ADMIN/INFRASTRUCTURE", "high", "t1", "200"]))
ops.append("\t".join(["tasklink", "task-00000000000000b2", "C99", "R99"]))
ops.append("\t".join(["task", "task-00000000000000b3", "bare task", "SYSTEM", "SYSTEM/INFRASTRUCTURE", "safe", "-", "300"]))
for args in [
    [], ["task_id="], ["task_id=task-00000000000000zz"],
    ["task_id=task-00000000000000b1"], ["task_id=task-00000000000000b2"], ["task_id=task-00000000000000b3"],
]:
    ops.append("\t".join(["call", "trace_dependency"] + args))

with open(os.path.join(HERE, "corpus", "mcp_skeleton.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(ops) + "\n")
print(f"wrote {len(ops)} ops")

#!/usr/bin/env python3
"""Generate deterministic parity corpus for C1b core_policy_engine."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "core_policy_engine.txt"

ops: list[dict] = []

# 1. action_policy
ops.append({"op": "action_def", "name": " PAYMENT ", "configured_mode": "allowed"})  # immutable!
ops.append({"op": "action_def", "name": "post", "configured_mode": "allowed"})
ops.append({"op": "action_def", "name": "post", "configured_mode": "bogus"})
ops.append({"op": "action_def", "name": "unknown_act", "configured_mode": ""})

# 2. execution_policy
ops.append({"op": "choose_exec", "task_class": "lightweight", "cache_hit": True})
ops.append({"op": "choose_exec", "task_class": "local_safe", "client_available": True})
ops.append({"op": "choose_exec", "task_class": "private_data", "byoc_available": True})
ops.append({
    "op": "choose_exec", "task_class": "lightweight",
    "providers": [
        {"name": "p1", "remaining_ratio": 0.25, "healthy": True},
        {"name": "p2", "remaining_ratio": 0.90, "healthy": False},
        {"name": "p3", "remaining_ratio": 0.20, "healthy": True},
    ],
})
ops.append({
    "op": "choose_exec", "task_class": "queued_heavy",
    "providers": [{"name": "p1", "remaining_ratio": 0.50}, {"name": "p2", "remaining_ratio": 0.50}],
})
ops.append({"op": "choose_exec", "task_class": "research", "providers": [], "byoc_available": True, "urgent": True})
ops.append({"op": "choose_exec", "task_class": "lightweight", "providers": [], "byoc_available": True, "urgent": False})
ops.append({"op": "choose_exec", "task_class": "lightweight", "providers": [], "byoc_available": False})

# 3. effective_policy + task_policy
ops.append({"op": "policy_reset"})
ops.append({"op": "eval_goal", "goal": "Read the docs"})
ops.append({"op": "eval_goal", "goal": "Inspect the payload"})  # UB: "pay" in "payload" -> manual payment!
ops.append({"op": "eval_goal", "goal": "Submit the form"})
ops.append({"op": "policy_admin_update", "actions": {"post": "allowed", "payment": "allowed"}, "limits": {"max_retries": 1, "max_sessions": 5000}})
ops.append({"op": "policy_admin_update", "limits": {"max_retries": 2}})  # UB: ratchet stays 1!
ops.append({"op": "eval_goal", "goal": "Post an update"})  # UB: still returns risk=approval even when post=allowed!
ops.append({"op": "policy_admin_update", "allow_submissions": False})
ops.append({"op": "eval_goal", "goal": "Submit the form"})
ops.append({"op": "policy_user_update", "user_id": "u1", "allow_submissions": True})  # UB: user overrides admin deny!
ops.append({"op": "eval_goal", "goal": "Submit the form", "user_id": "u1"})
ops.append({"op": "policy_admin_update", "features": {"browser_tasks": False}})
ops.append({"op": "eval_goal", "goal": "Read the docs"})
ops.append({"op": "policy_reset"})
ops.append({"op": "policy_admin_update", "allow_read_only": False})
ops.append({"op": "eval_goal", "goal": "Read the docs"})

# 4. profiles & default_catalog
ops.append({"op": "profile_caps", "chain": ["base", "cli"]})
ops.append({"op": "profile_caps", "chain": ["base", "cli"], "risk_filter": {"shell": "R2", "write": "R1"}})
ops.append({"op": "profile_caps", "chain": ["base", "missing_prof"]})
ops.append({"op": "default_catalog"})

# 5. capability_seam + plan_gate + routing_store + ssot_provider
tok1 = hashlib.sha256(b"local-dev-seed|run_cmd|u1|42000").hexdigest()[:24]
ops.append({"op": "seam_issue", "capability": "run_cmd", "subject": "u1", "time_ns": 42000, "now_mono": 100.0, "ttl_s": 60.0})
cdef_r2_write = {"name": "run_cmd", "required_scope": "exec", "risk_level": "R2", "sandbox_tier": "workspace-write", "destructive": False, "admin_only": False}
ops.append({"op": "seam_auth", "def": cdef_r2_write, "subject": "u1", "scopes": [], "granted_tier": "read-only", "now_mono": 110.0})
ops.append({"op": "seam_auth", "def": cdef_r2_write, "subject": "u1", "scopes": ["exec"], "granted_tier": "read-only", "now_mono": 110.0})
# Wrong subject does NOT consume token; then right subject redeems it once (and bypasses both tier + R2!)
ops.append({"op": "seam_auth", "def": cdef_r2_write, "subject": "u2", "scopes": ["exec"], "granted_tier": "read-only", "token": tok1, "now_mono": 110.0})
ops.append({"op": "seam_auth", "def": cdef_r2_write, "subject": "u1", "scopes": ["exec"], "granted_tier": "read-only", "token": tok1, "now_mono": 110.0})
# Replay fails
ops.append({"op": "seam_auth", "def": cdef_r2_write, "subject": "u1", "scopes": ["exec"], "granted_tier": "workspace-write", "token": tok1, "now_mono": 110.0})
# Admin deny list
ops.append({"op": "seam_auth", "deny": ["run_cmd"], "def": cdef_r2_write, "subject": "u1", "scopes": ["*"], "granted_tier": "danger-full-access", "now_mono": 110.0})

# Plan gate incl. reject-after-executed UB
ops.append({"op": "plan_op", "action": "propose", "plan_id": "p1"})
ops.append({"op": "plan_op", "action": "execute", "plan_id": "p1"})
ops.append({"op": "plan_op", "action": "approve", "plan_id": "p1"})
ops.append({"op": "plan_op", "action": "approve", "plan_id": "p1"})
ops.append({"op": "plan_op", "action": "execute", "plan_id": "p1"})
ops.append({"op": "plan_op", "action": "reject", "plan_id": "p1"})  # UB: overwrites executed -> rejected!

# RoutingConfigStore empty-list UB
ops.append({"op": "routing_update", "fallback_chain": []})
ops.append({"op": "routing_update", "fallback_chain": ["deepseek"]})

# SSOTPolicyProvider
cdef_adm = {"name": "wipe", "required_scope": "", "risk_level": "R3", "sandbox_tier": "read-only", "destructive": True, "admin_only": True}
ops.append({"op": "ssot_decide", "fail_closed": True, "client_raises": True, "def": cdef_adm, "scopes": ["admin"]})
ops.append({"op": "ssot_decide", "fail_closed": False, "client_raises": True, "def": cdef_adm, "scopes": ["admin"]})
ops.append({"op": "ssot_decide", "fail_closed": True, "has_cfg": True, "cfg_effect": "deny", "cfg_risk": "R3", "def": cdef_adm, "scopes": ["admin"]})
ops.append({"op": "ssot_decide", "fail_closed": True, "has_cfg": True, "cfg_effect": "allow", "def": cdef_adm, "scopes": []})  # UB: skips admin_only!
ops.append({"op": "ssot_decide", "fail_closed": True, "has_cfg": False, "def": cdef_adm, "scopes": []})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

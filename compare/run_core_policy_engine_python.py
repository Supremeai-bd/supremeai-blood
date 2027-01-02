#!/usr/bin/env python3
"""Reference Python runner for C1b core_policy_engine parity suite."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg" / "policy"


def _load():
    os.environ["POLICY_STORE_PATH"] = "/tmp/c1b_effective_policy_test.json"
    Path("/tmp/c1b_effective_policy_test.json").unlink(missing_ok=True)
    for pkg in ("core", "core.policy"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    def _imp(name, fname):
        spec = importlib.util.spec_from_file_location(name, str(CP / fname))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    ap = _imp("core.policy.action_policy", "action_policy.py")
    ep = _imp("core.policy.execution_policy", "execution_policy.py")
    eff = _imp("core.policy.effective_policy", "effective_policy.py")
    tp = _imp("core.policy.task_policy", "task_policy.py")
    pr = _imp("core.policy.profiles", "profiles.py")
    cs = _imp("core.policy.capability_seam", "capability_seam.py")
    ss = _imp("core.policy.ssot_provider", "ssot_provider.py")
    return ap, ep, eff, tp, pr, cs, ss


def _dump(o) -> str:
    return json.dumps(o, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    ap, ep, eff, tp, pr, cs, ss = _load()
    token_svc = cs.OneTimeApprovalToken("local-dev-seed")
    plan_gate = cs.PlanApprovalGate()
    routing_store = cs.RoutingConfigStore(cs.RoutingConfig(version=1, task_model_map={}, fallback_chain=["gpt-4o", "claude-3"]))

    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "action_def":
            cm = req.get("configured_mode") or None
            ad = ap.get_action_definition(req.get("name", ""), cm)
            out.append(_dump({"description": ad.description, "immutable": ad.immutable, "mode": ad.mode.value, "name": ad.name}))

        elif op == "choose_exec":
            provs = tuple(
                ep.ProviderBudget(
                    name=p["name"],
                    remaining_ratio=float(p["remaining_ratio"]),
                    healthy=bool(p.get("healthy", True)),
                    supports_task=bool(p.get("supports_task", True)),
                    authorized=bool(p.get("authorized", True)),
                )
                for p in req.get("providers", [])
            )
            d = ep.choose_execution(
                ep.TaskClass(req.get("task_class", "lightweight")),
                cache_hit=bool(req.get("cache_hit", False)),
                providers=provs,
                client_available=bool(req.get("client_available", False)),
                byoc_available=bool(req.get("byoc_available", False)),
                urgent=bool(req.get("urgent", False)),
            )
            out.append(_dump({"degraded": d.degraded, "mode": d.mode.value, "provider": d.provider or "", "reason": d.reason}))

        elif op == "policy_reset":
            Path("/tmp/c1b_effective_policy_test.json").unlink(missing_ok=True)
            eff.policy_store = eff.ConfigurablePolicyStore()
            out.append(_dump({"ok": True}))

        elif op == "policy_admin_update":
            rules = {}
            if "allow_read_only" in req:
                rules["allow_read_only"] = req["allow_read_only"]
            if "allow_submissions" in req:
                rules["allow_submissions"] = req["allow_submissions"]
            snap = eff.policy_store.update_admin(
                rules=rules or None,
                features=req.get("features") or None,
                actions=req.get("actions") or None,
                limits=req.get("limits") or None,
            )
            out.append(_dump({
                "max_retries": snap.limits["max_retries"],
                "max_sessions": snap.limits["max_sessions"],
                "version": snap.version,
            }))

        elif op == "policy_user_update":
            rules = {}
            if "allow_read_only" in req:
                rules["allow_read_only"] = req["allow_read_only"]
            if "allow_submissions" in req:
                rules["allow_submissions"] = req["allow_submissions"]
            snap = eff.policy_store.update_user(req["user_id"], rules)
            out.append(_dump({"version": snap.version}))

        elif op == "eval_goal":
            uid = req.get("user_id") or None
            d = tp.evaluate_goal(req.get("goal", ""), uid)
            out.append(_dump({"action": d.action, "allowed": d.allowed, "message": d.message, "risk": d.risk}))

        elif op == "profile_caps":
            reg = pr.ProfileRegistry()
            reg.register(pr.Profile("base", {}, ["read", "search"]))
            reg.register(pr.Profile("cli", {}, ["search", "write", "shell"]))
            try:
                caps = reg.surface_capabilities(req.get("chain", []), req.get("risk_filter") or None)
                out.append(_dump({"caps": caps, "error": "", "ok": True}))
            except KeyError as exc:
                # Extract missing profile name
                missing = [n for n in req.get("chain", []) if n not in ("base", "cli")][0]
                out.append(_dump({"caps": [], "error": f"missing:{missing}", "ok": False}))

        elif op == "default_catalog":
            ids = [p["id"] for p in pr.default_catalog().list_plugins()]
            out.append(_dump({"ids": ids}))

        elif op == "seam_issue":
            orig_ns = cs.time.time_ns
            orig_m = cs.time.monotonic
            cs.time.time_ns = lambda: int(req.get("time_ns", 1000))
            cs.time.monotonic = lambda: float(req.get("now_mono", 100.0))
            try:
                tok = token_svc.issue(req["capability"], req["subject"], float(req.get("ttl_s", 120.0)))
            finally:
                cs.time.time_ns = orig_ns
                cs.time.monotonic = orig_m
            out.append(_dump({"token": tok}))

        elif op == "seam_auth":
            orig_m = cs.time.monotonic
            cs.time.monotonic = lambda: float(req.get("now_mono", 100.0))
            try:
                dv = req["def"]
                cdef = cs.CapabilityDefinition(
                    name=dv["name"],
                    required_scope=dv.get("required_scope", ""),
                    risk_level=dv.get("risk_level", "R0"),
                    sandbox_tier=cs.SandboxTier(dv.get("sandbox_tier", "read-only")),
                    destructive=bool(dv.get("destructive", False)),
                    admin_only=bool(dv.get("admin_only", False)),
                )
                seam = cs.CapabilitySeam(cs.StaticPolicyProvider(deny=set(req.get("deny", []))), token_service=token_svc)
                seam.register(cdef)
                d = seam.authorize(
                    cdef.name,
                    req.get("subject", ""),
                    frozenset(req.get("scopes", [])),
                    granted_tier=cs.SandboxTier(req.get("granted_tier", "read-only")),
                    approval_token=req.get("token") or None,
                )
                out.append(_dump({
                    "allowed": d.allowed, "reason": d.reason,
                    "requires_one_time_approval": d.requires_one_time_approval,
                    "risk_level": d.risk_level,
                }))
            finally:
                cs.time.monotonic = orig_m

        elif op == "plan_op":
            act = req["action"]
            pid = req["plan_id"]
            try:
                if act == "propose":
                    p = plan_gate.propose(pid, "sum", "cap")
                elif act == "approve":
                    p = plan_gate.approve(pid)
                elif act == "reject":
                    p = plan_gate.reject(pid)
                elif act == "execute":
                    p = plan_gate.mark_executed(pid)
                else:
                    raise ValueError(act)
                out.append(_dump({"error_kind": "", "ok": True, "state": p.state}))
            except Exception as exc:
                cur_st = plan_gate._plans[pid].state if pid in plan_gate._plans else ""
                out.append(_dump({"error_kind": type(exc).__name__, "ok": False, "state": cur_st}))

        elif op == "routing_update":
            rc = routing_store.update({}, fallback_chain=req.get("fallback_chain", []))
            out.append(_dump({"fallback_chain": rc.fallback_chain, "version": rc.version}))

        elif op == "ssot_decide":
            dv = req["def"]
            cdef = cs.CapabilityDefinition(
                name=dv["name"],
                required_scope=dv.get("required_scope", ""),
                risk_level=dv.get("risk_level", "R0"),
                sandbox_tier=cs.SandboxTier(dv.get("sandbox_tier", "read-only")),
                destructive=bool(dv.get("destructive", False)),
                admin_only=bool(dv.get("admin_only", False)),
            )
            def _client(_k):
                if req.get("client_raises"):
                    raise RuntimeError("ssot down")
                if not req.get("has_cfg"):
                    return None
                c = {}
                if req.get("cfg_effect"):
                    c["effect"] = req["cfg_effect"]
                if req.get("cfg_scope"):
                    c["required_scope"] = req["cfg_scope"]
                if req.get("cfg_risk"):
                    c["risk_level"] = req["cfg_risk"]
                return c
            prov = ss.SSOTPolicyProvider(_client, fail_closed=bool(req.get("fail_closed", True)))
            d = prov.decide(cdef, frozenset(req.get("scopes", [])))
            out.append(_dump({"allowed": d.allowed, "reason": d.reason, "risk_level": d.risk_level}))
        else:
            raise ValueError(f"unknown op: {op}")

    Path("/tmp/c1b_effective_policy_test.json").unlink(missing_ok=True)
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

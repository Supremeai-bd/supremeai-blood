#!/usr/bin/env python3
"""Reference Python runner for C1c core_governance parity suite."""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg"


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


def _load():
    for pkg in ("core", "core.monitoring", "core.contracts", "core.governance", "governance"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m
    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    def _imp(name, path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    _imp("core.contracts.canonical", CP / "contracts" / "canonical.py")
    pt = _imp("core.governance.policy_types", CP / "governance" / "policy_types.py")
    sys.modules["governance.policy_types"] = pt
    pr = _imp("core.governance.policy_rules", CP / "governance" / "policy_rules.py")
    sys.modules["governance.policy_rules"] = pr
    rt = _imp("core.governance.routing_tiers", CP / "governance" / "routing_tiers.py")
    sys.modules["governance.routing_tiers"] = rt
    pe = _imp("core.governance.policy_engine", CP / "governance" / "policy_engine.py")
    eu = _imp("core.governance.eu_ai_act", CP / "governance" / "eu_ai_act.py")
    return pt, pr, rt, pe, eu


def _dump(o) -> str:
    return json.dumps(o, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    pt, pr, rt, pe, eu = _load()
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "eval_policy":
            rules = None
            if "rules" in req and req["rules"] is not None:
                rules = [
                    pt.PolicyRule(
                        rule_id=e.get("rule_id", ""),
                        name=e.get("name", ""),
                        description="",
                        scope=pt.PolicyScope(e.get("scope", "global")),
                        action=pt.PolicyAction(e.get("action", "allow")),
                        agent_roles=e.get("agent_roles", []),
                        task_types=e.get("task_types", []),
                        providers=e.get("providers", []),
                        max_cost_per_call_usd=e.get("max_cost_per_call_usd"),
                        require_health_status=e.get("require_health_status", []),
                        require_security_clearance=e.get("require_security_clearance", ""),
                        priority=int(e.get("priority", 100)),
                        enabled=bool(e.get("enabled", True)),
                    )
                    for e in req["rules"]
                ]
            ev = pe.evaluate_policies(
                agent_role=req.get("agent_role", ""),
                provider=req.get("provider", ""),
                task_type=req.get("task_type", ""),
                cost_per_call_usd=float(req.get("cost_per_call_usd", 0.0)),
                health_status=req.get("health_status", "healthy"),
                security_clearance=req.get("security_clearance", "low"),
                rules=rules,
            )
            enf = pe.enforce_policies(
                agent_role=req.get("agent_role", ""),
                provider=req.get("provider", ""),
                task_type=req.get("task_type", ""),
                cost_per_call_usd=float(req.get("cost_per_call_usd", 0.0)),
                health_status=req.get("health_status", "healthy"),
                security_clearance=req.get("security_clearance", "low"),
                rules=rules,
            )
            dk = ""
            if "health '" in ev.denial_reason:
                dk = "health"
            elif "provider blacklisted" in ev.denial_reason:
                dk = "blacklist"
            elif "exceeds limit" in ev.denial_reason:
                dk = "cost"
            out.append(_dump({
                "allowed": ev.allowed,
                "cost_limit_cents": int(round(ev.cost_limit_usd * 100)) if ev.cost_limit_usd is not None else None,
                "denial_kind": dk,
                "enforced": enf,
                "matched_ids": [r.rule_id for r in ev.matched_rules],
                "required_clearance": ev.required_security_clearance,
                "requires_approval": ev.requires_approval,
            }))

        elif op == "routing_decision":
            d = rt.make_routing_decision(
                action=req.get("action", ""),
                provider="groq",
                task_type="t",
                agent_id="a1",
                reason=req.get("reason", ""),
                approval_id=req.get("approval_id") or None,
            )
            out.append(_dump({
                "blocked": rt.is_blocked(d),
                "reason": d.reason,
                "result": d.result.value,
                "tier": d.tier.value,
            }))

        elif op == "is_blocked_result":
            d = rt.RoutingDecision(
                decision_id="rd-1",
                tier=rt.RoutingTier.ADMIN_ONLY,
                result=rt.DecisionResult(req["result"]),
                provider="p",
                task_type="t",
                agent_id="a",
                reason="r",
            )
            out.append(_dump({"blocked": rt.is_blocked(d)}))

        elif op == "eu_classify":
            a = eu.classify_risk(req.get("desc", ""))
            out.append(_dump({
                "matched_rule": a.matched_rule,
                "obligation_count": len(a.obligations),
                "tier": a.tier.value,
            }))

        elif op == "eu_penalty":
            p = eu.estimate_penalty(
                req.get("tier", "minimal"),
                float(req.get("turnover", 0.0)),
                is_repeated=bool(req.get("is_repeated", True)),
            )
            out.append(_dump({
                "flat_cap_cents": int(round(p["flat_cap_eur"] * 100)),
                "rule": p["rule"],
                "tier": p["tier"],
                "turnover_cap_cents": int(round(p["turnover_cap_eur"] * 100)),
                "worst_case_cents": int(round(p["worst_case_eur"] * 100)),
            }))

        elif op == "eu_doc_gap":
            g = eu.doc_gap_review(req.get("docs", []))
            out.append(_dump({
                "coverage_bps": int(round(g["coverage_ratio"] * 10000)),
                "covered_count": len(g["covered"]),
                "missing_count": len(g["missing"]),
            }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

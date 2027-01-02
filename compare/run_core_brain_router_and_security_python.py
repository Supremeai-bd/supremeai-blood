#!/usr/bin/env python3
"""Reference Python runner for Phase 3.1a `core_brain_router_and_security` parity suite."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAIN = ROOT / "reference" / "python" / "core_pkg" / "services" / "brain"


def _load():
    for pkg in ("core", "core.services", "core.services.brain"):
        m = types.ModuleType(pkg)
        m.__path__ = [str(BRAIN)] if pkg == "core.services.brain" else []
        sys.modules[pkg] = m

    def _imp(name: str, filename: str):
        spec = importlib.util.spec_from_file_location(name, str(BRAIN / filename))
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = "core.services.brain"
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    rtr = _imp("core.services.brain.router", "router.py")
    sp = _imp("core.services.brain.security_policy", "security_policy.py")
    tv = _imp("core.services.brain.trusted_verifiers", "trusted_verifiers.py")
    tver = _imp("core.services.brain.teaching_verifier", "teaching_verifier.py")
    return rtr, sp, tv, tver


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    rtr, sp, tv, tver = _load()
    out = []
    for raw in sys.stdin.read().splitlines():
        if not raw.strip():
            continue
        req = json.loads(raw)
        op = req["op"]

        if op == "is_destructive":
            out.append(_dump({"destructive": bool(rtr.is_destructive_task(req.get("text", "").lower()))}))

        elif op == "build_route_plan":
            p = rtr.build_route_plan(
                req.get("task", ""),
                complexity_hint=req.get("complexity_hint"),
                context_length=req.get("context_length"),
                preferred_provider=req.get("preferred_provider"),
            )
            out.append(_dump(p))

        elif op == "normalize_host":
            out.append(_dump({"host": sp.normalize_target_host(req.get("value"))}))

        elif op == "security_assessment":
            d = sp.evaluate_security_assessment(
                prompt=req.get("prompt", ""),
                task_type=req.get("task_type", "guidance"),
                target_environment=req.get("target_environment", "unknown"),
                target_host=req.get("target_host"),
                authorization_confirmed=bool(req.get("authorization_confirmed", False)),
                assessment_status=req.get("assessment_status", "unknown"),
                confirmed_findings=int(req.get("confirmed_findings", 0)),
                allowlisted_hosts=req.get("allowlisted_hosts") or [],
            )
            out.append(_dump(d))

        elif op == "trusted_verifiers":
            saved = os.environ.get("BRAIN_TRUSTED_VERIFIERS")
            try:
                os.environ["BRAIN_TRUSTED_VERIFIERS"] = req.get("env_csv", "")
                vs = sorted(tv.trusted_verifier_allowlist())
                out.append(_dump({"verifiers": vs}))
            finally:
                if saved is None:
                    os.environ.pop("BRAIN_TRUSTED_VERIFIERS", None)
                else:
                    os.environ["BRAIN_TRUSTED_VERIFIERS"] = saved

        elif op == "verify_teaching":
            saved = os.environ.get("BRAIN_TRUSTED_VERIFIERS")
            try:
                os.environ["BRAIN_TRUSTED_VERIFIERS"] = req.get("trusted_env_csv", "")
                try:
                    res = tver.verify_teaching_packet(
                        req.get("packet") or {},
                        known_goals=set(req.get("known_goals") or []),
                        known_strategies=set(req.get("known_strategies") or []),
                        candidate_keyed_terms=set(req.get("candidate_keyed_terms") or []) or None,
                        existing_keyed_token_sets=[set(x) for x in (req.get("existing_keyed_sets") or [])] or None,
                    )
                    out.append(_dump({
                        "error": "",
                        "gates": res["gates"],
                        "gates_sha256": res.get("gates_sha256"),
                        "goal_fingerprint": res.get("goal_fingerprint"),
                        "status": res["status"],
                        "strategy_fingerprint": res.get("strategy_fingerprint"),
                    }))
                except tver.TeachingPacketError as exc:
                    out.append(_dump({
                        "error": str(exc),
                        "gates": [],
                        "gates_sha256": None,
                        "goal_fingerprint": None,
                        "status": "error",
                        "strategy_fingerprint": None,
                    }))
            finally:
                if saved is None:
                    os.environ.pop("BRAIN_TRUSTED_VERIFIERS", None)
                else:
                    os.environ["BRAIN_TRUSTED_VERIFIERS"] = saved
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

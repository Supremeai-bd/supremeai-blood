#!/usr/bin/env python3
"""Reference Python runner for C1d core_cost_and_output_guard parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg"


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail=None):
        self.status_code = status_code
        self.detail = detail


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


def _load():
    for pkg in ("core", "core.monitoring", "core.messaging", "core.cache"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m
    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    fa = types.ModuleType("fastapi")
    fa.HTTPException = _FakeHTTPException
    sys.modules["fastapi"] = fa

    eb = types.ModuleType("core.messaging.event_bus")
    eb.ErrorContext = lambda **kw: kw
    eb.ErrorEvent = lambda **kw: kw
    eb.error_event_bus = types.SimpleNamespace(emit=lambda _e: None)
    sys.modules["core.messaging.event_bus"] = eb

    rm_state = {"get_raises": False, "incr_raises": False, "spent": 0.0}
    class _FakeRedis:
        async def get_cache(self, _k):
            if rm_state["get_raises"]:
                raise RuntimeError("redis down")
            return str(rm_state["spent"])
        async def incrbyfloat(self, _k, _v, ex_seconds=86400):
            if rm_state["incr_raises"]:
                raise RuntimeError("redis incr down")
            return rm_state["spent"] + _v
    rm_mod = types.ModuleType("core.cache.redis_manager")
    rm_mod.redis_manager = _FakeRedis()
    sys.modules["core.cache.redis_manager"] = rm_mod

    cfg_mod = types.ModuleType("core.config")
    cfg_mod.settings = types.SimpleNamespace(costguard_unattributed_daily_cap=1.0)
    sys.modules["core.config"] = cfg_mod

    def _imp(name, path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    cg = _imp("core.cost_guard", CP / "cost_guard.py")
    ov = _imp("core.output_validator", CP / "output_validator.py")
    return cg, ov, rm_state, cfg_mod


def _dump(o) -> str:
    return json.dumps(o, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    cg, ov, rm_state, cfg_mod = _load()
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "check_budget":
            if not req.get("has_db", True):
                db = None
            else:
                class _Snap:
                    exists = bool(req.get("doc_exists", True))
                    def to_dict(self):
                        return {"monthly_limit": req.get("monthly_limit", 0.0), "spent_amount": req.get("spent", 0.0)}
                class _Doc:
                    def get(self):
                        if req.get("db_raises"):
                            raise RuntimeError("db boom")
                        return _Snap()
                class _Col:
                    def document(self, _n): return _Doc()
                class _DB:
                    def collection(self, _p): return _Col()
                db = _DB()
            guard = cg.CostGuard(db=db)
            try:
                asyncio.run(guard.check_budget("t1", float(req.get("estimated", 0.0))))
                out.append(_dump({"detail": "", "error_kind": "", "ok": True, "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "error_kind": "HTTPException", "ok": False, "status_code": exc.status_code}))
            except RuntimeError as exc:
                out.append(_dump({"detail": str(exc), "error_kind": "RuntimeError", "ok": False, "status_code": 500}))

        elif op == "validate_budget":
            rm_state["get_raises"] = bool(req.get("redis_raises", False))
            rm_state["incr_raises"] = False
            rm_state["spent"] = float(req.get("spent", 0.0))
            guard = cg.CostGuard()
            ok = asyncio.run(guard.validate_budget("t1", req.get("tier", "free")))
            out.append(_dump({"allowed": bool(ok)}))

        elif op == "unattributed_budget":
            cfg_mod.settings.costguard_unattributed_daily_cap = float(req.get("cap", 1.0))
            rm_state["get_raises"] = bool(req.get("get_raises", False))
            rm_state["incr_raises"] = bool(req.get("incr_raises", False))
            rm_state["spent"] = float(req.get("spent", 0.0))
            guard = cg.CostGuard()
            try:
                asyncio.run(guard.check_unattributed_budget(float(req.get("estimated", 0.0))))
                out.append(_dump({"detail": "", "error_kind": "", "ok": True, "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "error_kind": "HTTPException", "ok": False, "status_code": exc.status_code}))

        elif op == "consensus":
            gen = ov.MultiAICodeGenerator()
            res = gen.generate_with_consensus(
                code_kimi=req.get("kimi", ""),
                code_deepseek=req.get("deepseek", ""),
                code_gpt=req.get("gpt", ""),
                code_claude=req.get("claude") if "claude" in req else None,
            )
            out.append(_dump({
                "code": res["code"],
                "confidence_milli": int(round(res["confidence"] * 1000)),
                "differences": sorted(res["differences"]),
            }))

        elif op == "score":
            sc = ov.EnhancedConfidenceScorer(rules_path=Path("/nonexistent"))
            sc.rules = {
                "hallucination_patterns": req.get("patterns", []),
                "scores": {
                    "factual_penalty": float(req.get("factual_pen", 0.1)),
                    "reliability_penalty": float(req.get("rel_pen", 0.1)),
                    "external_penalty": float(req.get("ext_pen", 0.1)),
                },
            }
            ctx = {
                "ai_reliability": float(req.get("ai_reliability", 0.9)),
                "external_score": float(req.get("external_score", 1.0)),
            }
            r = sc.score(req.get("output", ""), ctx)
            out.append(_dump({
                "badge": r["badge"], "color": r["color"],
                "overall_milli": int(round(r["overall"] * 1000)),
                "should_warn": bool(r["should_warn"]),
            }))

        elif op == "human_review":
            hp = ov.HumanReviewPolicy()
            conf = {"overall": float(req.get("overall", 1.0))}
            if "ai_reliability" in req:
                conf["ai_reliability"] = float(req["ai_reliability"])
            out.append(_dump({"requires_review": bool(hp.requires_human_review(req.get("output_type", "text"), conf))}))

        elif op == "validate_output":
            v = ov.OutputValidator()
            pats = req.get("patterns", [])
            thr = float(req.get("threshold", 0.7))
            v.enhanced_scorer.rules = {"hallucination_patterns": pats, "consensus_threshold": thr}
            v.hallucination_patterns = pats
            v.consensus_threshold = thr
            mc = v.multi_model_consensus(req.get("output", ""), "t")
            sr = v.self_reflect(req.get("output", ""))
            vr = v.validate(req.get("output", ""))
            out.append(_dump({
                "badge": vr["confidence"]["badge"],
                "consensus_score_milli": int(round(mc["consensus_score"] * 1000)),
                "is_valid": bool(vr["is_valid"]),
                "issue": sr["issues"][0] if sr["issues"] else "",
                "overall_milli": int(round(vr["confidence"]["overall"] * 1000)),
                "should_flag": bool(mc["should_flag"]),
                "should_warn_user": bool(vr["confidence"]["should_warn_user"]),
            }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

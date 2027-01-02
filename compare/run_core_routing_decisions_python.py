#!/usr/bin/env python3
"""Reference Python runner for Phase 3.5 `core_routing_decisions` parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg"
GP = ROOT / "reference" / "python" / "gateway_pkg"


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


def _install_pydantic_shim() -> None:
    if "pydantic" in sys.modules:
        return
    try:
        import pydantic  # noqa: F401
        return
    except ImportError:
        pass

    pm = types.ModuleType("pydantic")

    class _FieldInfo:
        def __init__(self, default=..., default_factory=None, **kw):
            self.default = default
            self.default_factory = default_factory

    def _Field(default=..., *, default_factory=None, **kw):
        return _FieldInfo(default=default, default_factory=default_factory)

    class _BaseModel:
        def __init__(self, **kwargs):
            cls = type(self)
            ann = {}
            for base in reversed(cls.__mro__):
                ann.update(getattr(base, "__annotations__", {}))
            for name in ann:
                if name in kwargs:
                    setattr(self, name, kwargs[name])
                elif hasattr(cls, name):
                    v = getattr(cls, name)
                    if isinstance(v, _FieldInfo):
                        if v.default_factory is not None:
                            setattr(self, name, v.default_factory())
                        elif v.default is not ...:
                            setattr(self, name, v.default)
                        else:
                            raise ValueError(f"missing {name}")
                    else:
                        setattr(self, name, v)
                else:
                    raise ValueError(f"missing {name}")

        def model_dump_json(self) -> str:
            return json.dumps(self.__dict__, default=str)

    pm.BaseModel = _BaseModel
    pm.Field = _Field
    sys.modules["pydantic"] = pm


def _load():
    _install_pydantic_shim()

    for pkg in ("core", "core.monitoring", "core.configuration", "core.routing"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    oc = types.ModuleType("core.configuration.operational_configs")
    def _load_json_dict(path: Path) -> dict:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return {k: v for k, v in raw.items() if not k.startswith("_") and isinstance(v, dict)}
    oc.load_json_dict = _load_json_dict
    sys.modules["core.configuration.operational_configs"] = oc

    def _imp(name: str, path: Path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    de = _imp("core.routing.decision_engine", CP / "routing" / "decision_engine.py")
    iv2 = _imp("core.routing.intent_router_v2", CP / "routing" / "intent_router_v2.py")
    iv1 = _imp("core.routing.intent_router", CP / "routing" / "intent_router.py")
    _imp("core.routing._task_router_models", CP / "routing" / "_task_router_models.py")
    tr = _imp("core.routing.task_router", CP / "routing" / "task_router.py")
    dp = _imp("core.routing.dag_planner", CP / "routing" / "dag_planner.py")

    # Load ai_routing.py redirecting its hardcoded gateway/model_registry.py path to gateway_pkg/model_registry.py
    ar_src = (CP / "routing" / "ai_routing.py").read_text(encoding="utf-8").replace(
        'Path(__file__).resolve().parents[2] / "gateway" / "model_registry.py"',
        repr(str(GP / "model_registry.py")),
    )
    ar = types.ModuleType("core.routing.ai_routing")
    ar.__file__ = str(CP / "routing" / "ai_routing.py")
    sys.modules["core.routing.ai_routing"] = ar
    exec(compile(ar_src, ar.__file__, "exec"), ar.__dict__)
    return de, iv1, iv2, tr, dp, ar


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    de_mod, iv1_mod, iv2_mod, tr_mod, dp_mod, ar_mod = _load()
    de = de_mod.DecisionEngine()
    ir1 = iv1_mod.IntentRouter()
    ir2 = iv2_mod.IntentRouterV2()

    clock = {"now": 1000.0}
    next_id = {"val": "t0"}

    class _DetTaskRouter(tr_mod.TaskRouter):
        @staticmethod
        def _now_epoch() -> float:
            return clock["now"]

        @staticmethod
        def _new_task_id() -> str:
            return next_id["val"]

    tr = _DetTaskRouter(lease_seconds=600, max_active_per_node=2)
    out = []

    for raw in sys.stdin.read().splitlines():
        if not raw.strip():
            continue
        req = json.loads(raw)
        op = req["op"]

        if op == "classify_task":
            r = de_mod.DecisionEngine.classify_task(req.get("title", ""), req.get("scope_paths") or [])
            out.append(_dump({
                "rationale": r.rationale,
                "recommended_role": str(r.recommended_role),
                "requires_approval": bool(r.requires_approval),
                "risk_tier": r.risk_tier,
            }))

        elif op == "decide_reset":
            de = de_mod.DecisionEngine()
            de._min_confidence = float(req.get("min_confidence", 0.6))
            out.append('{"ok":true}')

        elif op == "decide":
            ctx = {
                "cache_key": req.get("cache_key", ""),
                "risk_flags": req.get("risk_flags") or [],
                "recent_error_rate": float(req.get("recent_error_rate", 0.0)),
                "sandbox_passed": req.get("sandbox_passed"),
            }
            r = asyncio.run(de.decide(ctx))
            out.append(_dump({
                "action": r["action"],
                "confidence": float(r["confidence"]),
                "history_len": len(de.decision_history),
                "reason": r["reason"],
            }))

        elif op == "intent_v1":
            r = ir1.route(req.get("prompt", ""))
            p = r.payload or {}
            out.append(_dump({
                "action_type": r.action_type,
                "confidence": float(r.confidence),
                "deploy_target": p.get("target"),
                "filename": p.get("filename"),
                "label": r.label,
                "language": p.get("language"),
                "operations": list(p.get("operations") or []),
                "requires_confirmation": bool(r.requires_confirmation),
                "setting_changes": list(p.get("changes") or []),
                "target_module": r.target_module,
            }))

        elif op == "intent_v2_regex":
            r = ir2._route_regex(req.get("prompt", ""))
            out.append(_dump({
                "action_type": r.action_type,
                "confidence": float(r.confidence),
                "label": r.label,
                "requires_confirmation": bool(r.requires_confirmation),
                "target_module": r.target_module,
            }))

        elif op == "tr_reset":
            tr = _DetTaskRouter(
                lease_seconds=int(req.get("lease_seconds", 600)),
                max_active_per_node=int(req.get("max_active_per_node", 2)),
            )
            out.append('{"ok":true}')

        elif op == "tr_submit":
            clock["now"] = float(req.get("now", 1000.0))
            next_id["val"] = req.get("task_id", "")
            try:
                rec = asyncio.run(tr.submit_task(
                    task_type=req.get("task_type", "bash"),
                    title=req.get("title", "t"),
                    required_capabilities=req.get("required_capabilities") or [],
                    target_role=req.get("target_role"),
                    priority=int(req.get("priority", 5)),
                    max_attempts=int(req.get("max_attempts", 3)),
                ))
                out.append(_dump({
                    "attempts": rec.attempts,
                    "error": "",
                    "ok": True,
                    "reaped": [],
                    "status": rec.status,
                    "task_id": rec.task_id,
                }))
            except ValueError as exc:
                msg = str(exc)
                if msg.startswith("invalid task_type"):
                    msg = f"invalid task_type '{req.get('task_type', '')}'"
                out.append(_dump({
                    "attempts": 0,
                    "error": msg,
                    "ok": False,
                    "reaped": [],
                    "status": None,
                    "task_id": None,
                }))

        elif op == "tr_claim":
            clock["now"] = float(req.get("now", 1000.0))
            try:
                reaped = asyncio.run(tr.reap_expired_leases())
                claimed = asyncio.run(tr.claim_task(
                    node_id=req.get("node_id", "n1"),
                    role=req.get("role"),
                    capabilities=req.get("capabilities") or [],
                    lease_seconds=req.get("lease_seconds"),
                ))
                if claimed is None:
                    out.append(_dump({
                        "attempts": 0, "error": "", "ok": True, "reaped": reaped,
                        "status": None, "task_id": None,
                    }))
                else:
                    rec = tr._tasks[claimed.task_id]
                    out.append(_dump({
                        "attempts": rec.attempts, "error": "", "ok": True, "reaped": reaped,
                        "status": rec.status, "task_id": rec.task_id,
                    }))
            except ValueError as exc:
                out.append(_dump({
                    "attempts": 0, "error": str(exc), "ok": False, "reaped": [],
                    "status": None, "task_id": None,
                }))

        elif op == "tr_claim_specific":
            clock["now"] = float(req.get("now", 1000.0))
            tid = req.get("task_id", "")
            try:
                reaped = asyncio.run(tr.reap_expired_leases())
                claimed = asyncio.run(tr._claim_specific(
                    tid,
                    node_id=req.get("node_id", "n1"),
                    lease_seconds=req.get("lease_seconds"),
                ))
                rec = tr._tasks[tid]
                out.append(_dump({
                    "attempts": rec.attempts, "error": "", "ok": True, "reaped": reaped,
                    "status": rec.status, "task_id": claimed.task_id if claimed else None,
                }))
            except (ValueError, KeyError) as exc:
                msg = exc.args[0] if isinstance(exc, KeyError) else str(exc)
                out.append(_dump({
                    "attempts": 0, "error": msg, "ok": False, "reaped": reaped if isinstance(exc, KeyError) else [],
                    "status": None, "task_id": None,
                }))

        elif op == "tr_renew":
            clock["now"] = float(req.get("now", 1000.0))
            try:
                rec = asyncio.run(tr.renew_lease(
                    req.get("task_id", ""),
                    node_id=req.get("node_id", "n1"),
                    lease_seconds=req.get("lease_seconds"),
                ))
                out.append(_dump({
                    "attempts": rec.attempts, "error": "", "ok": True, "reaped": [],
                    "status": rec.status, "task_id": rec.task_id,
                }))
            except (ValueError, KeyError, PermissionError) as exc:
                msg = exc.args[0] if isinstance(exc, KeyError) else str(exc)
                out.append(_dump({
                    "attempts": 0, "error": msg, "ok": False, "reaped": [],
                    "status": None, "task_id": None,
                }))

        elif op == "tr_complete":
            clock["now"] = float(req.get("now", 1000.0))
            try:
                rec = asyncio.run(tr.complete_task(req.get("task_id", ""), node_id=req.get("node_id", "n1")))
                out.append(_dump({
                    "attempts": rec.attempts, "error": "", "ok": True, "reaped": [],
                    "status": rec.status, "task_id": rec.task_id,
                }))
            except (KeyError, PermissionError) as exc:
                msg = exc.args[0] if isinstance(exc, KeyError) else str(exc)
                out.append(_dump({
                    "attempts": 0, "error": msg, "ok": False, "reaped": [],
                    "status": None, "task_id": None,
                }))

        elif op == "tr_fail":
            clock["now"] = float(req.get("now", 1000.0))
            try:
                rec = asyncio.run(tr.fail_task(
                    req.get("task_id", ""),
                    node_id=req.get("node_id", "n1"),
                    error=req.get("error", "boom"),
                ))
                out.append(_dump({
                    "attempts": rec.attempts, "error": "", "ok": True, "reaped": [],
                    "status": rec.status, "task_id": rec.task_id,
                }))
            except (KeyError, PermissionError) as exc:
                msg = exc.args[0] if isinstance(exc, KeyError) else str(exc)
                out.append(_dump({
                    "attempts": 0, "error": msg, "ok": False, "reaped": [],
                    "status": None, "task_id": None,
                }))

        elif op == "tr_cancel":
            tid = req.get("task_id", "")
            try:
                rec = asyncio.run(tr.cancel_task(tid))
                out.append(_dump({
                    "attempts": rec.attempts, "error": "", "ok": True, "reaped": [],
                    "status": rec.status, "task_id": rec.task_id,
                }))
            except (KeyError, ValueError) as exc:
                msg = exc.args[0] if isinstance(exc, KeyError) else str(exc)
                rec = tr._tasks.get(tid)
                out.append(_dump({
                    "attempts": rec.attempts if rec else 0,
                    "error": msg, "ok": False, "reaped": [],
                    "status": rec.status if rec else None, "task_id": None,
                }))

        elif op == "tr_stats":
            clock["now"] = float(req.get("now", 1000.0))
            s = asyncio.run(tr.queue_stats())
            out.append(_dump({
                "cancelled": s["cancelled"],
                "done": s["done"],
                "failed": s["failed"],
                "leased": s["leased"],
                "pending": s["pending"],
            }))

        elif op == "dag_plan":
            planner = dp_mod.DAGPlanner()
            for n in req.get("nodes") or []:
                planner.add_task(dp_mod.TaskNode(
                    task_id=n["id"],
                    title=n["id"],
                    target_repo="repo",
                    dependencies=set(n.get("deps") or []),
                ))
            try:
                order = planner.topological_sort()
                pos = {tid: idx for idx, tid in enumerate(order)}
                valid = all(
                    pos[dep] < pos[n["id"]]
                    for n in (req.get("nodes") or [])
                    for dep in (n.get("deps") or [])
                )
                tiers = planner.compute_execution_tiers()
                out.append(_dump({"error": "", "ok": True, "tiers": tiers, "topo_valid": valid}))
            except (KeyError, dp_mod.CycleDetectedError) as exc:
                msg = exc.args[0] if isinstance(exc, KeyError) else str(exc)
                out.append(_dump({"error": msg, "ok": False, "tiers": [], "topo_valid": False}))

        elif op == "ai_route":
            r = ar_mod.route(req.get("task", ""))
            out.append(_dump({
                "fallback": list(r.fallback),
                "model": r.model,
                "provider": r.provider,
                "task": r.task,
                "tasks": ar_mod.list_tasks(),
            }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

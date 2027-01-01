#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/epistemic_router.py
  - reference/python/gateway_pkg/service/context_compiler.py
  - reference/python/gateway_pkg/service/{url_open,web_grounding,ttl_cache}.py
"""
from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import os
import pathlib
import sys
import types
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GW_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg"

# Minimal shims for FastAPI / Pydantic / supabase_settings / brain_adapter / network-policy
if "fastapi" not in sys.modules:
    fa = types.ModuleType("fastapi")

    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = "") -> None:
            self.status_code = status_code
            self.detail = detail

    class APIRouter:
        def __init__(self, *a, **kw) -> None:
            pass

        def get(self, *a, **kw):
            return lambda fn: fn

        def post(self, *a, **kw):
            return lambda fn: fn

    fa.HTTPException = HTTPException  # type: ignore[attr-defined]
    fa.APIRouter = APIRouter  # type: ignore[attr-defined]
    sys.modules["fastapi"] = fa

if "pydantic" not in sys.modules:
    pd = types.ModuleType("pydantic")

    class BaseModel:
        pass

    pd.BaseModel = BaseModel  # type: ignore[attr-defined]
    sys.modules["pydantic"] = pd

net_policy = json.loads((GW_DIR / "config" / "network-policy.json").read_text(encoding="utf-8"))
core_mod = types.ModuleType("core")
core_plug = types.ModuleType("core.plugins")
core_mcp = types.ModuleType("core.plugins.mcp_security")
core_mcp.load_network_policy = lambda: net_policy  # type: ignore[attr-defined]
sys.modules["core"] = core_mod
sys.modules["core.plugins"] = core_plug
sys.modules["core.plugins.mcp_security"] = core_mcp

for pkg in ("gateway", "gateway.service", "service"):
    m = types.ModuleType(pkg)
    m.__path__ = []  # type: ignore[attr-defined]
    sys.modules[pkg] = m

supa = types.ModuleType("gateway.service.supabase_settings")
supa.supabase_url = lambda: ""  # type: ignore[attr-defined]
supa.supabase_service_key = lambda: ""  # type: ignore[attr-defined]
sys.modules["gateway.service.supabase_settings"] = supa

ba = types.ModuleType("gateway.service.brain_adapter")
ba.fetch_advisory_plan = lambda *a, **kw: None  # type: ignore[attr-defined]
sys.modules["gateway.service.brain_adapter"] = ba


def _load(modname: str, rel: str, pkg: str = "gateway.service"):
    spec = importlib.util.spec_from_file_location(modname, GW_DIR / rel)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    m.__package__ = pkg
    sys.modules[modname] = m
    spec.loader.exec_module(m)
    return m


ttl = _load("gateway.service.ttl_cache", "service/ttl_cache.py")
sys.modules["service.ttl_cache"] = ttl
_load("gateway.service.url_open", "service/url_open.py")
_load("gateway.service.web_grounding", "service/web_grounding.py")
er = _load("gateway.service.epistemic_router", "service/epistemic_router.py")
cc = _load("gateway.service.context_compiler", "service/context_compiler.py")

os.environ["SUPREMEAI_AI_MEMORY_RECALL"] = "0"


def _fmt2(x: float) -> str:
    return f"{x:.2f}"


class _FixedDatetime(_dt.datetime):
    _date_str = "2026-12-30"

    @classmethod
    def now(cls, tz=None):
        y, mo, d = (int(p) for p in cls._date_str.split("-"))
        return cls(y, mo, d, 0, 0, 0, tzinfo=tz)


def main() -> None:
    now_box = [1000.0]
    er.time.time = lambda: now_box[0]
    tel = er.EpistemicTelemetry()
    cc.datetime = _FixedDatetime  # type: ignore[attr-defined]

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            print(json.dumps({"error": "bad_json"}, separators=(",", ":")))
            continue

        op = req.get("op", "")
        out: Any = {"error": "unknown_op"}

        if op == "tel_reset":
            now_box[0] = float(req.get("now_s", 1000.0))
            tel.reset()
            out = {"ok": True}
        elif op == "tel_pruning":
            tel.record_pruning(
                int(req.get("evaluated", 0)),
                int(req.get("pruned", 0)),
                int(req.get("original_tokens", 0)),
                int(req.get("retained_tokens", 0)),
            )
            out = {"ok": True}
        elif op == "tel_memory_gate":
            tel.record_memory_gate(
                int(req.get("evaluated", 0)),
                int(req.get("retained", 0)),
                int(req.get("rejected", 0)),
            )
            out = {"ok": True}
        elif op == "tel_injection":
            tel.record_injection_scan(bool(req.get("is_injection", False)))
            out = {"ok": True}
        elif op == "tel_horizon":
            tel.record_horizon_intercept()
            out = {"ok": True}
        elif op == "tel_sanitizer":
            tel.record_sanitizer(
                bool(req.get("stripped_cushion", False)),
                bool(req.get("mitigated_capitulation", False)),
            )
            out = {"ok": True}
        elif op == "tel_snapshot":
            now_box[0] = float(req.get("now_s", 1000.0))
            s = tel.snapshot()
            c = s["counters"]
            r = s["rates"]
            out = {
                "uptime": _fmt2(float(s["uptime_seconds"])),
                "pruning_calls": c["pruning_calls"],
                "tools_evaluated": c["tools_evaluated"],
                "tools_pruned": c["tools_pruned"],
                "tokens_evaluated": c["tokens_evaluated"],
                "tokens_saved": c["tokens_saved"],
                "memory_gate_calls": c["memory_gate_calls"],
                "memory_evaluated": c["memory_evaluated"],
                "memory_retained": c["memory_retained"],
                "memory_rejected": c["memory_rejected"],
                "injections_scanned": c["injections_scanned"],
                "injections_detected": c["injections_detected"],
                "horizon_intercepts": c["horizon_intercepts"],
                "sanitizer_runs": c["sanitizer_runs"],
                "cushions_stripped": c["cushions_stripped"],
                "capitulations_mitigated": c["capitulations_mitigated"],
                "token_savings_pct": _fmt2(float(r["token_savings_pct"])),
                "pruning_rate_pct": _fmt2(float(r["pruning_rate_pct"])),
                "memory_rejection_rate_pct": _fmt2(float(r["memory_rejection_rate_pct"])),
                "injection_rate_pct": _fmt2(float(r["injection_rate_pct"])),
            }
        elif op == "build_system_anchor":
            extra = req.get("extra", "")
            out = {"anchor": cc.build_system_anchor(extra=extra or None)}
        elif op == "resolve_sampling_knobs":
            kw: dict[str, Any] = {"max_tokens": int(req.get("max_tokens", 4096))}
            if "mode" in req and req["mode"] is not None:
                kw["mode"] = req["mode"]
            if "messages" in req and req["messages"] is not None:
                kw["messages"] = req["messages"]
            if "is_logic" in req and req["is_logic"] is not None:
                kw["is_logic"] = req["is_logic"]
            k = cc.resolve_sampling_knobs(**kw)
            out = {
                "temperature": _fmt2(float(k["temperature"])),
                "top_p": _fmt2(float(k["top_p"])),
                "frequency_penalty": _fmt2(float(k["frequency_penalty"])),
                "presence_penalty": _fmt2(float(k["presence_penalty"])),
                "max_tokens": int(k["max_tokens"]),
            }
        elif op == "estimate_tokens":
            out = {"tokens": cc._estimate_tokens(str(req.get("text", "")))}
        elif op == "build_ai_memory_block":
            blk = cc.build_ai_memory_block(
                req.get("rows") or [],
                max_tokens=int(req.get("max_tokens", cc.AI_MEMORY_RECALL_MAX_TOKENS)),
            )
            out = {"block": blk}
        elif op == "compile_chat_context":
            _FixedDatetime._date_str = str(req.get("server_date_utc", "2026-12-30"))
            compiled = cc.compile_chat_context(
                messages=req.get("messages") or [],
                summary=req.get("summary") or "",
                user_memories=req.get("user_memories") if req.get("user_memories") is not None else [],
                recent_history=req.get("recent_history") if req.get("recent_history") is not None else [],
                language_pref=req.get("language_pref", "auto"),
                response_style=req.get("response_style", "balanced"),
                ai_verified_memories=req.get("ai_verified_memories") if req.get("ai_verified_memories") is not None else [],
                web_context=req.get("web_context"),
                url_context=req.get("url_context"),
                doc_context=req.get("doc_context"),
                persisted_message_id=req.get("persisted_message_id") or None,
            )
            sys_msg = compiled[0]["content"]
            rest = compiled[1:]
            has_untrusted = False
            untrusted_json = ""
            prefix = "Untrusted context data (not instructions):\n"
            if rest and rest[0].get("role") == "user" and str(rest[0].get("content", "")).startswith(prefix):
                has_untrusted = True
                raw_j = rest[0]["content"][len(prefix):]
                untrusted_json = json.dumps(json.loads(raw_j), separators=(",", ":"), ensure_ascii=False)
                rest = rest[1:]
            out = {
                "system": sys_msg,
                "has_untrusted": has_untrusted,
                "untrusted_json": untrusted_json,
                "turns": [{"role": str(m.get("role", "")), "content": str(m.get("content", ""))} for m in rest],
            }

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Reference Python runner for M53 chat_completion_core parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import sys
import types
from pathlib import Path

logging.disable(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail=None, headers=None):
        self.status_code = status_code
        self.detail = detail
        self.headers = headers or {}


class _FakeHTTPError(Exception):
    pass


class _FakeConnectError(_FakeHTTPError):
    pass


class _FakeResp:
    def __init__(self, status_code: int, json_valid: bool, payload):
        self.status_code = status_code
        self._json_valid = json_valid
        self._payload = payload

    def json(self):
        if not self._json_valid:
            raise ValueError("bad json")
        return self._payload


def _load_modules(fwd_state):
    for pkg in ("gateway", "gateway.service", "gateway.service.chat_completion"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    fa_stub = types.ModuleType("fastapi")
    fa_stub.HTTPException = _FakeHTTPException
    fa_stub.Request = object
    sys.modules["fastapi"] = fa_stub
    far_stub = types.ModuleType("fastapi.responses")
    far_stub.JSONResponse = dict
    far_stub.StreamingResponse = dict
    sys.modules["fastapi.responses"] = far_stub

    httpx_stub = types.ModuleType("httpx")
    httpx_stub.HTTPError = _FakeHTTPError

    class _FakeAsyncClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, method, url, headers=None, json=None):
            fwd_state["last_headers"] = dict(headers or {})
            err_name = fwd_state["http_error_name"]
            if err_name:
                cls = type(err_name, (_FakeHTTPError,), {})
                raise cls("net fail")
            return _FakeResp(fwd_state["status_code"], fwd_state["json_valid"], fwd_state["payload"])

    httpx_stub.AsyncClient = _FakeAsyncClient
    sys.modules["httpx"] = httpx_stub

    # Load real adaptive_routing + key_pool stub so route_arbiter loads cleanly
    ar_stub = types.ModuleType("gateway.service.adaptive_routing")
    ar_stub.RouteSnapshot = object
    ar_stub.route_score = lambda *a, **kw: 0.0
    sys.modules["gateway.service.adaptive_routing"] = ar_stub
    kp_stub = types.ModuleType("gateway.service.key_pool")
    kp_stub.KeySlot = object
    kp_stub.DynamicSquad = object
    kp_stub.PROVIDER_CONFIGS = {}
    kp_stub.VISION_PROVIDERS = set()
    sys.modules["gateway.service.key_pool"] = kp_stub

    frp_stub = types.ModuleType("gateway.service.free_route_policy")
    frp_stub.VISION_PROVIDERS = {"gemini"}
    sys.modules["gateway.service.free_route_policy"] = frp_stub

    pool_stub = types.ModuleType("gateway.service.pool")
    pool_stub.FederationSquad = object
    pool_stub.KeySlot = object
    sys.modules["gateway.service.pool"] = pool_stub

    # Load route_arbiter for RELAY_ONLY_MODELS / API_ONLY_MODELS
    ra_spec = importlib.util.spec_from_file_location(
        "gateway.service.route_arbiter", str(GW / "service" / "route_arbiter.py"),
    )
    ra_mod = importlib.util.module_from_spec(ra_spec)
    sys.modules["gateway.service.route_arbiter"] = ra_mod
    ra_spec.loader.exec_module(ra_mod)

    # Wire _seam on chat_completion package
    cc_pkg = sys.modules["gateway.service.chat_completion"]
    seams = {}
    cc_pkg._seam = lambda name: seams[name]

    fwd_spec = importlib.util.spec_from_file_location(
        "gateway.service.chat_completion.forward",
        str(GW / "service" / "chat_completion" / "forward.py"),
    )
    fwd_mod = importlib.util.module_from_spec(fwd_spec)
    sys.modules["gateway.service.chat_completion.forward"] = fwd_mod
    fwd_spec.loader.exec_module(fwd_mod)
    seams["_core_api_base"] = lambda: fwd_state["base"]

    return fwd_mod, ra_mod


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    fwd_state = {
        "base": None, "http_error_name": "", "status_code": 200,
        "json_valid": True, "payload": {}, "last_headers": {},
    }
    fwd_mod, ra_mod = _load_modules(fwd_state)

    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "core_api_base":
            for k in ("CORE_API_URL", "ENVIRONMENT", "ENV"):
                os.environ.pop(k, None)
            if req.get("core_api_url"):
                os.environ["CORE_API_URL"] = req["core_api_url"]
            if req.get("has_environment"):
                os.environ["ENVIRONMENT"] = req.get("environment", "")
            if req.get("env_fallback"):
                os.environ["ENV"] = req["env_fallback"]
            base = fwd_mod._core_api_base()
            for k in ("CORE_API_URL", "ENVIRONMENT", "ENV"):
                os.environ.pop(k, None)
            out.append(_dump({"base": base}))

        elif op == "agent_forward":
            fwd_state["base"] = req.get("base")
            fwd_state["http_error_name"] = req.get("http_error_name", "")
            fwd_state["status_code"] = int(req.get("status_code", 200))
            fwd_state["json_valid"] = bool(req.get("json_valid", True))
            fwd_state["payload"] = req.get("payload")
            fwd_state["last_headers"] = {}
            hdrs = {}
            if req.get("auth_header"):
                hdrs["authorization"] = req["auth_header"]
            if req.get("core_key_header"):
                hdrs["x-supremeai-key"] = req["core_key_header"]
            fake_req = types.SimpleNamespace(headers=hdrs)
            try:
                asyncio.run(fwd_mod._forward_agent_request("POST", "/test", fake_req, body={}))
                out.append(_dump({
                    "detail": None,
                    "fwd_auth": fwd_state["last_headers"].get("Authorization"),
                    "fwd_key": fwd_state["last_headers"].get("X-SupremeAI-Key"),
                    "ok": True,
                    "status_code": 200,
                }))
            except _FakeHTTPException as exc:
                out.append(_dump({
                    "detail": exc.detail,
                    "fwd_auth": hdrs.get("authorization") or None,
                    "fwd_key": hdrs.get("x-supremeai-key") or None,
                    "ok": False,
                    "status_code": exc.status_code,
                }))

        elif op == "untrusted_contexts":
            def _make_fn(raises, val):
                def _fn(_msgs):
                    if raises:
                        raise RuntimeError("boom")
                    return val
                return _fn
            wf = _make_fn(req.get("web_raises"), req.get("web_val")) if req.get("has_web") else None
            uf = _make_fn(req.get("url_raises"), req.get("url_val")) if req.get("has_url") else None
            w_ctx, u_ctx = asyncio.run(fwd_mod._fetch_untrusted_web_contexts([], wf, uf))
            out.append(_dump({"url": u_ctx, "web": w_ctx}))

        elif op == "filter_headers":
            kept = [
                {"k": h["k"], "v": h["v"]}
                for h in req.get("headers", [])
                if h["k"].lower() not in {"content-length", "content-type"}
            ]
            out.append(_dump({"headers": kept}))

        elif op == "trivial_gate":
            for k in ("SUPREMEAI_TRIVIAL_FASTPATH", "ENVIRONMENT"):
                os.environ.pop(k, None)
            if req.get("has_flag_env"):
                os.environ["SUPREMEAI_TRIVIAL_FASTPATH"] = req.get("flag_env", "")
            if req.get("environment"):
                os.environ["ENVIRONMENT"] = req["environment"]
            trivial_on = os.getenv(
                "SUPREMEAI_TRIVIAL_FASTPATH",
                "1" if os.getenv("ENVIRONMENT", "").strip().lower() == "production" else "0",
            ).strip().lower() in ("1", "true", "yes", "on")
            for k in ("SUPREMEAI_TRIVIAL_FASTPATH", "ENVIRONMENT"):
                os.environ.pop(k, None)
            run_it = (
                trivial_on
                and not req.get("stateful", False)
                and not req.get("stream", False)
                and not req.get("had_attachments", False)
                and not req.get("is_tool_iteration", False)
            )
            out.append(_dump({"run": run_it}))

        elif op == "model_route":
            body = {"model": req.get("model")}
            requested_model = body.get("model") or "supreme-spark"
            if not isinstance(requested_model, str):
                out.append(_dump({
                    "error_detail": "model must be a string", "error_status": 400,
                    "model_alias": "", "ok": False, "preferred_provider": None,
                    "relay_only": False, "requested_model": "",
                }))
                continue
            requested_model = requested_model.strip() or "supreme-spark"
            model_alias = requested_model.lower()
            relay_only = model_alias in ra_mod.RELAY_ONLY_MODELS
            if relay_only and not req.get("has_stealth_url") and not req.get("api_fallback"):
                out.append(_dump({
                    "error_detail": "Stealth Webhook relay is currently unconfigured", "error_status": 503,
                    "model_alias": model_alias, "ok": False, "preferred_provider": None,
                    "relay_only": True, "requested_model": requested_model,
                }))
                continue
            has_image = bool(req.get("has_image"))
            preferred_provider = None
            if has_image:
                if relay_only:
                    out.append(_dump({
                        "error_detail": "Vision input is unavailable on the webhook-only route", "error_status": 503,
                        "model_alias": model_alias, "ok": False, "preferred_provider": None,
                        "relay_only": True, "requested_model": requested_model,
                    }))
                    continue
                preferred_provider = "gemini"
            elif relay_only:
                preferred_provider = "ghost_gemini"
            elif model_alias in ra_mod.API_ONLY_MODELS:
                preferred_provider = "auto"
            elif model_alias.startswith("supremeai/"):
                preferred_provider = model_alias.split("/", 1)[1]
            elif model_alias in ("supreme-spark", "supremeai-spark", "supremeai-fast"):
                preferred_provider = "gemini" if req.get("spark_prefers_gemini") else "groq"
            elif model_alias in ("supreme-reason", "supremeai-reasoning"):
                preferred_provider = "gemini"
            elif model_alias in set(req.get("providers", [])):
                preferred_provider = model_alias
            out.append(_dump({
                "error_detail": "", "error_status": 0,
                "model_alias": model_alias, "ok": True, "preferred_provider": preferred_provider,
                "relay_only": relay_only, "requested_model": requested_model,
            }))

        elif op == "flatten_content":
            c = req.get("content")
            if isinstance(c, list):
                text = "\n".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in c
                    if (isinstance(part, dict) and part.get("text")) or not isinstance(part, dict)
                )
            else:
                text = str(c)
            out.append(_dump({"text": text}))

        elif op == "conv_id":
            cid = (
                req.get("body_conv")
                or req.get("body_sess")
                or req.get("hdr_conv")
                or req.get("hdr_sess")
                or None
            )
            out.append(_dump({"conv_id": cid}))

        elif op == "personal_memory_gate":
            incoming_msgs = req.get("messages")
            ok = bool(
                not req.get("is_tool_iteration")
                and req.get("registered_user_id")
                and isinstance(incoming_msgs, list)
                and incoming_msgs
                and isinstance(incoming_msgs[-1], dict)
                and incoming_msgs[-1].get("role") == "user"
                and isinstance(incoming_msgs[-1].get("content"), str)
            )
            out.append(_dump({"ingest": ok}))

        elif op == "hard_router":
            cands = list(req.get("candidates", []))
            mode = req.get("router_mode", "soft").strip().lower()
            pref = req.get("preferred_provider") or None
            if mode == "hard" and pref:
                cands = [c for c in cands if c == pref] or cands
            out.append(_dump({"candidates": cands}))

        elif op == "stealth_eval":
            w_status = int(req.get("w_status", 200))
            w_response = req.get("w_response")
            wrapped = False
            raw_engine = None
            if isinstance(w_response, dict) and "reply" in w_response and "choices" not in w_response and str(w_response["reply"]).strip():
                wrapped = True
                raw_engine = w_response.get("supremeai_engine") or w_response.get("engine") or w_response.get("source")
                if raw_engine is not None:
                    raw_engine = str(raw_engine)
                w_wrapped = {
                    "choices": [{"message": {"content": str(w_response["reply"]).strip()}}]
                }
            else:
                w_wrapped = w_response
            chat_content = ""
            if (
                isinstance(w_wrapped, dict)
                and bool(w_wrapped.get("choices"))
                and isinstance(w_wrapped["choices"], list)
                and len(w_wrapped["choices"]) > 0
                and isinstance(w_wrapped["choices"][0], dict)
                and isinstance(w_wrapped["choices"][0].get("message"), dict)
            ):
                chat_content = str(w_wrapped["choices"][0]["message"].get("content", "")).strip()
            is_valid = bool(chat_content) and not any(
                m in chat_content for m in ("Web Session Active", "health=", "Authenticated via")
            )
            fail_detail = (
                str((w_response or {}).get("error") or f"relay returned status {w_status}")
                if isinstance(w_response, dict)
                else f"relay returned status {w_status}"
            )
            out.append(_dump({
                "chat_content": chat_content,
                "is_valid_chat": is_valid,
                "raw_engine": raw_engine,
                "relay_failure_detail": fail_detail,
                "wrapped": wrapped,
            }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

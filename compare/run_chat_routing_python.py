#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/chat_completion/routing.py
  - reference/python/gateway_pkg/service/chat_completion/identity.py
  - reference/python/gateway_pkg/service/{route_arbiter,auth_identity,keygen,adaptive_routing}.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import sys
import types
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GW_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg"

# Minimal FastAPI HTTPException + Request shim
if "fastapi" not in sys.modules:
    fa = types.ModuleType("fastapi")

    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = "") -> None:
            self.status_code = status_code
            self.detail = detail

    class Request:
        def __init__(self, headers: dict[str, str], cookies: dict[str, str]) -> None:
            self.headers = {k.lower(): v for k, v in headers.items()}
            self.cookies = dict(cookies)

    fa.HTTPException = HTTPException  # type: ignore[attr-defined]
    fa.Request = Request  # type: ignore[attr-defined]
    sys.modules["fastapi"] = fa

HTTPException = sys.modules["fastapi"].HTTPException
Request = sys.modules["fastapi"].Request

# Package hierarchy matching upstream gateway.service.chat_completion
for pkg in ("gateway", "gateway.service", "gateway.service.providers", "gateway.service.chat_completion", "service"):
    m = types.ModuleType(pkg)
    m.__path__ = []  # type: ignore[attr-defined]
    sys.modules[pkg] = m

# Stub pool for route_arbiter import
pool_mod = types.ModuleType("gateway.service.pool")
pool_mod.PROVIDER_SLOTS = []  # type: ignore[attr-defined]
pool_mod.squad = None  # type: ignore[attr-defined]
pool_mod.FederationSquad = object  # type: ignore[attr-defined]
pool_mod.KeySlot = object  # type: ignore[attr-defined]
sys.modules["gateway.service.pool"] = pool_mod
sys.modules["service.pool"] = pool_mod

# Controllable _seam values matching chat_completion/__init__.py
_SEAM_VALUES: dict[str, Any] = {
    "CHAT_ROUTE_DEADLINE_S": 15.0,
    "CHAT_FIRST_TOKEN_TIMEOUT_S": 8.0,
    "CHAT_CONNECT_TIMEOUT_S": 8.0,
}


def _seam(name: str) -> Any:
    return _SEAM_VALUES[name]


sys.modules["gateway.service.chat_completion"]._seam = _seam  # type: ignore[attr-defined]


def _load(modname: str, rel: str, pkg: str):
    spec = importlib.util.spec_from_file_location(modname, GW_DIR / rel)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    m.__package__ = pkg
    sys.modules[modname] = m
    spec.loader.exec_module(m)
    return m


ar = _load("gateway.service.adaptive_routing", "service/adaptive_routing.py", "gateway.service")
sys.modules["service.adaptive_routing"] = ar
sys.modules["adaptive_routing"] = ar

we = _load("gateway.service.providers.web_engines", "service/providers/web_engines.py", "gateway.service.providers")
frp = _load("gateway.service.free_route_policy", "service/free_route_policy.py", "gateway.service")
sys.modules["service.free_route_policy"] = frp

ra = _load("gateway.service.route_arbiter", "service/route_arbiter.py", "gateway.service")
sys.modules["gateway.service.chat_completion.route_arbiter"] = ra
sys.modules["route_arbiter"] = ra

kg = _load("gateway.service.keygen", "service/keygen.py", "gateway.service")
sys.modules["service.keygen"] = kg
sys.modules["keygen"] = kg

ai = _load("gateway.service.auth_identity", "service/auth_identity.py", "gateway.service")
sys.modules["service.auth_identity"] = ai
sys.modules["gateway.service.chat_completion.auth_identity"] = ai
sys.modules["auth_identity"] = ai

routing = _load("gateway.service.chat_completion.routing", "service/chat_completion/routing.py", "gateway.service.chat_completion")
identity = _load("gateway.service.chat_completion.identity", "service/chat_completion/identity.py", "gateway.service.chat_completion")

_MANAGED_ENV = [
    "ENABLE_API_FALLBACK",
    "CHAT_ROUTE_DEADLINE_S",
    "VISION_ROUTE_DEADLINE_S",
    "VISION_FIRST_TOKEN_TIMEOUT_S",
    "SUPREMEAI_MASTER_KEY",
    "API_KEY_SIGNING_SECRET",
    "TEST_A",
    "TEST_B",
    "TEST_C",
]


def _with_env(env: dict[str, str], fn):
    saved = {k: os.environ.get(k) for k in set(_MANAGED_ENV) | set(env.keys())}
    try:
        for k in _MANAGED_ENV:
            os.environ.pop(k, None)
        for k, v in env.items():
            os.environ[k] = v
        return fn()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _fmt3(x: float) -> str:
    return f"{x:.3f}"


def main() -> None:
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
        env = {str(k): str(v) for k, v in (req.get("env") or {}).items()}
        out: Any = {"error": "unknown_op"}

        if op == "spark_prefers_gemini":
            out = {"gemini": routing._spark_prefers_gemini(req.get("messages"), req.get("language_pref"))}
        elif op == "api_fallback_enabled":
            out = {"enabled": _with_env(env, routing._api_fallback_enabled)}
        elif op == "deadlines":
            model = str(req.get("model", ""))
            _SEAM_VALUES["CHAT_ROUTE_DEADLINE_S"] = float(req.get("seam_route_deadline_s", 15.0))
            _SEAM_VALUES["CHAT_FIRST_TOKEN_TIMEOUT_S"] = float(req.get("seam_first_token_s", 8.0))
            _SEAM_VALUES["CHAT_CONNECT_TIMEOUT_S"] = float(req.get("seam_connect_s", 8.0))

            def _calc():
                return {
                    "budget": _fmt3(routing._route_budget_s(model)),
                    "route_deadline": _fmt3(routing._route_deadline_for(model)),
                    "first_token": _fmt3(routing._first_token_timeout_for(model)),
                    "connect": _fmt3(routing._connect_timeout_for(model)),
                    "vision_route": _fmt3(routing._vision_route_deadline_s()),
                    "vision_ft": _fmt3(routing._vision_first_token_s()),
                    "vision_connect": _fmt3(routing._vision_connect_s()),
                }

            out = _with_env(env, _calc)
        elif op == "optional_int_env":
            names = [str(x) for x in (req.get("names") or [])]
            out = {"value": _with_env(env, lambda: identity._optional_int_env(*names))}
        elif op in ("extract_user_id", "extract_registered_user_id"):
            now_s = int(req.get("now_s", 1700000000))
            orig_time = kg.time.time
            kg.time.time = lambda: float(now_s)
            try:
                r = Request(
                    headers={
                        "authorization": str(req.get("authorization", "")),
                        "x-supremeai-key": str(req.get("x_supremeai_key", "")),
                    },
                    cookies={"supremeai_guest_session": str(req.get("guest_cookie", ""))},
                )
                fn = identity._extract_user_id if op == "extract_user_id" else identity._extract_registered_user_id
                try:
                    uid = _with_env(env, lambda: fn(r))
                    out = {"ok": True, "status": 200, "user_id": uid, "detail": ""}
                except HTTPException as exc:
                    out = {"ok": False, "status": exc.status_code, "user_id": "", "detail": exc.detail}
            finally:
                kg.time.time = orig_time

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

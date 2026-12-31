#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/keygen.py
  - reference/python/gateway_pkg/service/auth_identity.py

Stdlib-only (injects minimal `fastapi.HTTPException`/`Request` and `user_store_security` stubs).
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
SVC_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service"


class _HTTPException(Exception):
    def __init__(self, status_code: int, detail: str = "") -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class _Request:
    def __init__(self, headers: dict[str, str], cookies: dict[str, str]) -> None:
        self.headers = {k.lower(): v for k, v in headers.items()}
        self.cookies = cookies


_SRV_STATE: dict[str, Any] = {
    "db_error": False,
    "active_session": False,
    "has_api_key_auth": False,
    "api_key_type": "",
}


def _api_key_auth_record(entropy: str, key: str) -> dict[str, Any] | None:
    if _SRV_STATE["db_error"]:
        raise RuntimeError("db unavailable")
    if _SRV_STATE["has_api_key_auth"]:
        return {"key_type": _SRV_STATE["api_key_type"]}
    return None


def _gateway_session_is_active(entropy: str, key: str) -> bool:
    if _SRV_STATE["db_error"]:
        raise RuntimeError("db unavailable")
    return bool(_SRV_STATE["active_session"])


def _load_modules():
    if "fastapi" not in sys.modules:
        fa = types.ModuleType("fastapi")
        fa.HTTPException = _HTTPException  # type: ignore[attr-defined]
        fa.Request = _Request  # type: ignore[attr-defined]
        sys.modules["fastapi"] = fa

    pkg = types.ModuleType("_aid_pkg")
    pkg.__path__ = [str(SVC_DIR)]  # type: ignore[attr-defined]
    sys.modules["_aid_pkg"] = pkg

    uss = types.ModuleType("_aid_pkg.user_store_security")
    uss.api_key_auth_record = _api_key_auth_record  # type: ignore[attr-defined]
    uss.gateway_session_is_active = _gateway_session_is_active  # type: ignore[attr-defined]
    sys.modules["_aid_pkg.user_store_security"] = uss

    kg_spec = importlib.util.spec_from_file_location("_aid_pkg.keygen", SVC_DIR / "keygen.py")
    assert kg_spec and kg_spec.loader
    kg_mod = importlib.util.module_from_spec(kg_spec)
    sys.modules["_aid_pkg.keygen"] = kg_mod
    kg_spec.loader.exec_module(kg_mod)

    ai_spec = importlib.util.spec_from_file_location("_aid_pkg.auth_identity", SVC_DIR / "auth_identity.py")
    assert ai_spec and ai_spec.loader
    ai_mod = importlib.util.module_from_spec(ai_spec)
    sys.modules["_aid_pkg.auth_identity"] = ai_mod
    ai_spec.loader.exec_module(ai_mod)
    return kg_mod, ai_mod


kg, ai = _load_modules()

_ENV_KEYS = (
    "SUPREMEAI_MASTER_KEY",
    "API_KEY_SIGNING_SECRET",
    "JWT_SECRET",
    "ENV",
    "ENVIRONMENT",
    "SUPREMEAI_ENV",
    "APP_ENV",
)


def _apply_env(env: dict[str, str]) -> None:
    for k in _ENV_KEYS:
        os.environ.pop(k, None)
    for k, v in env.items():
        os.environ[str(k)] = str(v)


def handle(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    _apply_env(req.get("env") or {})
    now_s = int(req.get("now_s", 1700000000))
    ss = req.get("server_state") or {}
    _SRV_STATE["db_error"] = bool(ss.get("db_error", False))
    _SRV_STATE["active_session"] = bool(ss.get("active_session", False))
    _SRV_STATE["has_api_key_auth"] = bool(ss.get("has_api_key_auth", False))
    _SRV_STATE["api_key_type"] = str(ss.get("api_key_type", ""))

    orig_time = kg.time.time
    kg.time.time = lambda: float(now_s)  # type: ignore[assignment]
    try:
        if op == "is_registered":
            return {"registered": ai.is_registered_user_id(str(req.get("user_id", "")))}

        if op == "extract_token":
            r = _Request(
                {
                    "authorization": str(req.get("authorization", "")),
                    "x-supremeai-key": str(req.get("x_supremeai_key", "")),
                },
                {},
            )
            return {"token": ai.extract_token(r)}

        if op == "verified_guest":
            g = ai.verified_guest_claims(str(req.get("token", "")))
            if g is None:
                return {"ok": False}
            return {"ok": True, "entropy": str(g.get("entropy") or "")}

        if op == "resolve_token":
            try:
                uid = ai.resolve_user_id_from_token(
                    str(req.get("token", "")),
                    bool(req.get("require_registered", False)),
                )
                return {"user_id": uid}
            except _HTTPException as exc:
                return {"status": exc.status_code, "detail": exc.detail}

        if op == "resolve_request":
            r = _Request(
                {
                    "authorization": str(req.get("authorization", "")),
                    "x-supremeai-key": str(req.get("x_supremeai_key", "")),
                },
                {"supremeai_guest_session": str(req.get("guest_cookie", ""))},
            )
            try:
                uid = ai.resolve_user_id(r, bool(req.get("require_registered", False)))
                return {"user_id": uid}
            except _HTTPException as exc:
                return {"status": exc.status_code, "detail": exc.detail}

        return {"error": "unknown_op"}
    finally:
        kg.time.time = orig_time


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
        print(json.dumps(handle(req), separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

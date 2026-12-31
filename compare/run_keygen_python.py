#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/keygen.py

Stdlib-only; injects deterministic `time.time`, `secrets.token_hex`, env vars,
and a stub `service.user_store_security` module for durable server-state checks.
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
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "keygen.py"

# Stub `service.user_store_security` so relative/fallback import in keygen.py resolves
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


_pkg = types.ModuleType("_kg_pkg")
_pkg.__path__ = [str(MOD_PATH.parent)]  # type: ignore[attr-defined]
sys.modules["_kg_pkg"] = _pkg

_uss = types.ModuleType("_kg_pkg.user_store_security")
_uss.api_key_auth_record = _api_key_auth_record  # type: ignore[attr-defined]
_uss.gateway_session_is_active = _gateway_session_is_active  # type: ignore[attr-defined]
sys.modules["_kg_pkg.user_store_security"] = _uss

_spec = importlib.util.spec_from_file_location("_kg_pkg.keygen", MOD_PATH)
assert _spec and _spec.loader
kg = importlib.util.module_from_spec(_spec)
sys.modules["_kg_pkg.keygen"] = kg
_spec.loader.exec_module(kg)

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


def handle(req: dict[str, Any]) -> Any:
    op = req.get("op", "")
    _apply_env(req.get("env") or {})

    if op == "secret":
        try:
            return {"secret": kg.get_signing_secret()}
        except RuntimeError:
            return {"exc": "RuntimeError"}

    if op == "generate":
        now_s = int(req.get("now_s", 1700000000))
        ent = str(req.get("entropy", "0123456789abcdef0123456789abcdef"))
        orig_time = kg.time.time
        orig_tok = kg.secrets.token_hex
        kg.time.time = lambda: float(now_s)  # type: ignore[assignment]
        kg.secrets.token_hex = lambda n=16: ent  # type: ignore[assignment]
        try:
            k = kg.generate_key(
                client_name=str(req.get("client", "client")),
                quota=str(req.get("quota", "standard")),
                ttl_seconds=req.get("ttl_seconds"),
            )
            return {"key": k}
        except ValueError:
            return {"exc": "ValueError"}
        except RuntimeError:
            return {"exc": "RuntimeError"}
        finally:
            kg.time.time = orig_time
            kg.secrets.token_hex = orig_tok

    if op == "verify":
        now_s = int(req.get("now_s", 1700000000))
        ss = req.get("server_state") or {}
        _SRV_STATE["db_error"] = bool(ss.get("db_error", False))
        _SRV_STATE["active_session"] = bool(ss.get("active_session", False))
        _SRV_STATE["has_api_key_auth"] = bool(ss.get("has_api_key_auth", False))
        _SRV_STATE["api_key_type"] = str(ss.get("api_key_type", ""))
        orig_time = kg.time.time
        kg.time.time = lambda: float(now_s)  # type: ignore[assignment]
        try:
            return kg.verify_key(
                str(req.get("key", "")),
                check_server_state=bool(req.get("check_server_state", True)),
            )
        finally:
            kg.time.time = orig_time

    return {"error": "unknown_op"}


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

#!/usr/bin/env python3
"""Reference Python runner for Phase 3.2a `core_security_input_and_origin` parity suite."""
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
CP = ROOT / "reference" / "python" / "core_pkg"


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def critical(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail: str = ""):
        self.status_code = status_code
        self.detail = detail


class _FakeJSONResponse:
    def __init__(self, status_code: int, content=None, headers=None):
        self.status_code = status_code
        self.content = content or {}
        self.headers = dict(headers or {})


def _load():
    for pkg in ("core", "core.monitoring", "core.configuration", "core.middleware", "core.security"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    cfg = types.ModuleType("core.config")
    cfg.settings = types.SimpleNamespace(
        service_role="user",
        env="production",
        user_cors_origins=[],
        cors_origins=[],
        admin_cors_origins=[],
        supremeai_public_paths=["/health"],
        is_origin_bypass_allowed=False,
        allowed_hosts=["api.supremeai.lat"],
        _is_test_environment=lambda: True,
    )
    sys.modules["core.config"] = cfg

    fa = types.ModuleType("fastapi")
    fa.HTTPException = _FakeHTTPException
    fa.Request = object
    fa.status = types.SimpleNamespace(
        HTTP_200_OK=200,
        HTTP_403_FORBIDDEN=403,
        HTTP_413_REQUEST_ENTITY_TOO_LARGE=413,
        HTTP_415_UNSUPPORTED_MEDIA_TYPE=415,
    )
    fa_resp = types.ModuleType("fastapi.responses")
    fa_resp.JSONResponse = _FakeJSONResponse
    sys.modules["fastapi"] = fa
    sys.modules["fastapi.responses"] = fa_resp

    st_mw = types.ModuleType("starlette.middleware.base")
    class _BaseHTTPMiddleware:
        def __init__(self, app):
            self.app = app
    st_mw.BaseHTTPMiddleware = _BaseHTTPMiddleware
    sys.modules["starlette"] = types.ModuleType("starlette")
    sys.modules["starlette.middleware"] = types.ModuleType("starlette.middleware")
    sys.modules["starlette.middleware.base"] = st_mw

    def _imp(name: str, path: Path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    cp = _imp("core.configuration.config_parsers", CP / "configuration" / "config_parsers.py")
    _imp("core.middleware.cors_policy", CP / "middleware" / "cors_policy.py")
    is_mod = _imp("core.security.input_sanitizer", CP / "security" / "input_sanitizer.py")
    pi_mod = _imp("core.security.prompt_injection", CP / "security" / "prompt_injection.py")
    ov_mod = _imp("core.security.origin_validator", CP / "security" / "origin_validator.py")
    uv_mod = _imp("core.security.upload_validator", CP / "security" / "upload_validator.py")
    return cp, is_mod, pi_mod, ov_mod, uv_mod, cfg.settings


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    cp, is_mod, pi_mod, ov_mod, uv_mod, settings = _load()
    san = is_mod.InputSanitizer()
    out = []
    for raw in sys.stdin.read().splitlines():
        if not raw.strip():
            continue
        req = json.loads(raw)
        op = req["op"]

        if op == "sanitize_prompt":
            r = san.sanitize(req.get("prompt", ""))
            if not r["is_valid"]:
                out.append(_dump({
                    "budget": None,
                    "is_ambiguous": False,
                    "is_valid": False,
                    "prompt": "",
                    "reason": r["reason"],
                    "time": None,
                }))
            else:
                out.append(_dump({
                    "budget": r["constraints"]["budget"],
                    "is_ambiguous": bool(r["is_ambiguous"]),
                    "is_valid": True,
                    "prompt": r["prompt"],
                    "reason": "",
                    "time": r["constraints"]["time"],
                }))

        elif op == "sanitize_helpers":
            s_str = is_mod.InputSanitizer.sanitize_string(req.get("text", ""), int(req.get("max_length", 1000)))
            try:
                id_val = is_mod.InputSanitizer.sanitize_identifier(req.get("identifier", ""))
                id_ok, id_err = True, ""
            except ValueError as exc:
                id_val, id_ok, id_err = "", False, str(exc)
            sqli = is_mod.InputSanitizer.contains_sql_injection(req.get("sql", ""))
            bval = is_mod.InputSanitizer.sanitize_boolean(req.get("bool_str", ""))
            out.append(_dump({
                "bool_val": bool(bval),
                "id_error": id_err,
                "id_ok": id_ok,
                "id_val": id_val,
                "sanitized_str": s_str,
                "sqli": bool(sqli),
            }))

        elif op == "detect_injection":
            r = pi_mod.detect_injection(req.get("text", ""), threshold=float(req.get("threshold", 0.3)))
            out.append(_dump({
                "is_injection": bool(r.is_injection),
                "matched": list(r.matched),
                "sanitized": r.sanitized,
                "score": round(r.score, 6),
            }))

        elif op == "parse_origins":
            parsed = cp.parse_origin_list(req.get("raw", ""))
            env_val = req.get("env_val")
            defs = frozenset(req.get("defaults") or [])
            saved = os.environ.get("__TEST_ORIGINS_VAR")
            try:
                if env_val is None:
                    os.environ.pop("__TEST_ORIGINS_VAR", None)
                else:
                    os.environ["__TEST_ORIGINS_VAR"] = str(env_val)
                loaded = sorted(ov_mod._load_origins("__TEST_ORIGINS_VAR", defs))
            finally:
                if saved is None:
                    os.environ.pop("__TEST_ORIGINS_VAR", None)
                else:
                    os.environ["__TEST_ORIGINS_VAR"] = saved
            out.append(_dump({"loaded": loaded, "parsed": list(parsed)}))

        elif op == "origin_check":
            saved_env = os.environ.get("ENV")
            try:
                os.environ["ENV"] = req.get("env_var", "production")
                settings.env = req.get("settings_env", "production")
                settings.is_origin_bypass_allowed = bool(req.get("bypass_allowed", False))
                settings.supremeai_public_paths = list(req.get("public_paths") or [])
                settings.allowed_hosts = list(req.get("allowed_hosts") or [])
                mw = ov_mod.TrustedOriginMiddleware(app=None)
                allowed_set = set(req.get("allowed_origins") or [])
                # Monkeypatch allowed_origins property cleanly on a subclass
                class _MW(ov_mod.TrustedOriginMiddleware):
                    @property
                    def allowed_origins(self):
                        return allowed_set
                mw = _MW(app=None)
                hdrs = {}
                if req.get("origin") is not None:
                    hdrs["Origin"] = req["origin"]
                if req.get("host") is not None:
                    hdrs["Host"] = req["host"]
                fake_req = types.SimpleNamespace(
                    method=req.get("method", "GET"),
                    headers=hdrs,
                    url=types.SimpleNamespace(path=req.get("path", "/api/chat"), scheme="https"),
                    client=types.SimpleNamespace(host="1.2.3.4"),
                )
                async def _call_next(_r):
                    return _FakeJSONResponse(200, {"detail": "ok"}, {})
                resp = asyncio.run(mw.dispatch(fake_req, _call_next))
                is_pub = any(
                    fake_req.url.path == p or (p != "/" and fake_req.url.path.startswith(p))
                    for p in settings.supremeai_public_paths
                ) and fake_req.method != "OPTIONS"
                detail = "public" if is_pub else (
                    resp.content.get("detail") or resp.content.get("status") or "ok"
                )
                out.append(_dump({
                    "allow_origin": resp.headers.get("Access-Control-Allow-Origin"),
                    "allowed": resp.status_code == 200,
                    "detail": detail,
                    "status_code": resp.status_code,
                }))
            finally:
                if saved_env is None:
                    os.environ.pop("ENV", None)
                else:
                    os.environ["ENV"] = saved_env

        elif op == "validate_upload":
            class _FakeFile:
                def __init__(self, fn, ct, n):
                    self.filename = fn
                    self.content_type = ct
                    self._n = n
                async def read(self):
                    return b"x" * self._n
                async def seek(self, _p):
                    return 0
            try:
                asyncio.run(uv_mod.validate_upload(
                    _FakeFile(req.get("filename", ""), req.get("content_type", ""), int(req.get("byte_len", 0)))
                ))
                out.append(_dump({"detail": "", "ok": True, "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "ok": False, "status_code": exc.status_code}))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

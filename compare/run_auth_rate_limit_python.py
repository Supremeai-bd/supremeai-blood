#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/auth_rate_limit.py

Stdlib-only; reads JSON-lines from stdin, emits compact JSON-lines to stdout.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import pathlib
import sys
from typing import Any

logging.disable(logging.CRITICAL)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "auth_rate_limit.py"

spec = importlib.util.spec_from_file_location("auth_rate_limit_ref", MOD_PATH)
assert spec and spec.loader
arl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arl)

_ENV_KEYS = (
    "LOGIN_RATE_WINDOW_SECONDS",
    "LOGIN_RATE_MAX_PER_IP",
    "LOGIN_RATE_MAX_PER_EMAIL",
)


def _with_env(env_map: dict[str, str]):
    saved = {k: os.environ.get(k) for k in _ENV_KEYS}
    for k in _ENV_KEYS:
        if k in env_map:
            os.environ[k] = str(env_map[k])
        else:
            os.environ.pop(k, None)
    return saved


def _restore_env(saved: dict[str, str | None]) -> None:
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def handle(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    if op == "reset":
        arl.reset_rate_limits()
        arl._BUCKET_CAP = int(req.get("cap", 10_000))
        return {"ok": True}

    if op == "email_bucket":
        return {"bucket": arl._email_bucket(str(req.get("email", "")))}

    if op == "limits":
        saved = _with_env(req.get("env") or {})
        try:
            win, mip, mem = arl._limits()
        finally:
            _restore_env(saved)
        return {
            "window_s": f"{win:.1f}",
            "max_per_ip": mip,
            "max_per_email": mem,
        }

    if op == "check":
        saved = _with_env(req.get("env") or {})
        now = float(req.get("now", 0.0))
        orig_time = arl.time.time
        arl.time.time = lambda: now  # type: ignore[assignment]
        try:
            allowed, retry = arl.check_login_attempt(
                str(req.get("ip", "")),
                str(req.get("email", "")),
            )
        finally:
            arl.time.time = orig_time  # type: ignore[assignment]
            _restore_env(saved)
        return {
            "allowed": allowed,
            "retry_after_s": f"{retry:.3f}",
            "bucket_count": len(arl._hits),
        }

    if op == "keys":
        return {"keys": list(arl._hits.keys())}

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

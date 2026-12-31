#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/relay_health.py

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
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "relay_health.py"

spec = importlib.util.spec_from_file_location("relay_health_ref", MOD_PATH)
assert spec and spec.loader
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)

_ENV_KEYS = (
    "SUPREMEAI_RELAY_COOLDOWN_S",
    "SUPREMEAI_RELAY_FAILURE_THRESHOLD",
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


def _fmt_state(st: dict[str, Any]) -> dict[str, Any]:
    out = {
        "relay": st["relay"],
        "state": st["state"],
        "down_remaining_s": f"{st['down_remaining_s']:.1f}",
    }
    if "consecutive_failures" in st:
        out["consecutive_failures"] = st["consecutive_failures"]
        out["last_status"] = st["last_status"]
        out["last_reason"] = st["last_reason"]
        out["total_failures"] = st["total_failures"]
        out["total_successes"] = st["total_successes"]
    return out


def handle(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    if op == "reset":
        rh.reset_for_tests()
        rh._MAX_ENTRIES = int(req.get("max_entries", 64))
        return {"ok": True}

    if op == "relay_key":
        u = str(req.get("url", ""))
        return {"key": rh.relay_key(u), "mask": rh.mask_host(u)}

    if op == "fail":
        saved = _with_env(req.get("env") or {})
        now = float(req.get("now", 0.0))
        orig_mono = rh.time.monotonic
        rh.time.monotonic = lambda: now  # type: ignore[assignment]
        try:
            rh.note_relay_failure(
                str(req.get("url", "")),
                status=int(req.get("status", 0)),
                reason=str(req.get("reason", "")),
            )
        finally:
            rh.time.monotonic = orig_mono  # type: ignore[assignment]
            _restore_env(saved)
        return {"count": len(rh._STATE)}

    if op == "success":
        now = float(req.get("now", 0.0))
        orig_mono = rh.time.monotonic
        rh.time.monotonic = lambda: now  # type: ignore[assignment]
        try:
            rh.note_relay_success(str(req.get("url", "")))
        finally:
            rh.time.monotonic = orig_mono  # type: ignore[assignment]
        return {"count": len(rh._STATE)}

    if op == "is_down":
        now = float(req.get("now", 0.0))
        return {"down": rh.is_relay_down(str(req.get("url", "")), now=now)}

    if op == "state":
        now = float(req.get("now", 0.0))
        orig_mono = rh.time.monotonic
        rh.time.monotonic = lambda: now  # type: ignore[assignment]
        try:
            st = rh.relay_state(str(req.get("url", "")))
        finally:
            rh.time.monotonic = orig_mono  # type: ignore[assignment]
        return _fmt_state(st)

    if op == "snapshot":
        now = float(req.get("now", 0.0))
        orig_mono = rh.time.monotonic
        rh.time.monotonic = lambda: now  # type: ignore[assignment]
        try:
            items = [_fmt_state(x) for x in rh.snapshot()]
        finally:
            rh.time.monotonic = orig_mono  # type: ignore[assignment]
        return {"items": items}

    if op == "purge":
        cleared = rh.purge()
        return {"cleared": cleared, "count": len(rh._STATE)}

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

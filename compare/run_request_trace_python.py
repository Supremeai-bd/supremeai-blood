#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/request_trace.py

Stdlib-only; reads JSON-lines from stdin, emits compact JSON-lines to stdout.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "request_trace.py"

spec = importlib.util.spec_from_file_location("request_trace_ref", MOD_PATH)
assert spec and spec.loader
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class _CaptureHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


_cap = _CaptureHandler()
rt.logger.handlers = [_cap]
rt.logger.propagate = False
rt.logger.setLevel(logging.DEBUG)

_orig_mono = rt.time.monotonic
rt.time.monotonic = lambda: 0.0  # type: ignore[assignment]
_trace = rt.RequestTrace(model=None)
rt.time.monotonic = _orig_mono  # type: ignore[assignment]


def handle(req: dict[str, Any]) -> dict[str, Any]:
    global _trace
    op = req.get("op", "")
    now = float(req.get("now", 0.0))
    rt.time.monotonic = lambda: now  # type: ignore[assignment]
    try:
        if op == "new":
            model = req.get("model")
            _trace = rt.RequestTrace(model=model if model else None)
            return {"ok": True}

        if op == "set_meta":
            if "model" in req:
                _trace.model = req["model"] if req["model"] else None
            if "lane" in req:
                _trace.lane = req["lane"] if req["lane"] else None
            if "provider" in req:
                _trace.provider = req["provider"] if req["provider"] else None
            return {"ok": True}

        if op == "mark":
            dur = _trace.mark(str(req.get("stage", "")))
            return {"elapsed_ms": f"{dur:.3f}", "stage_count": len(_trace._order)}

        if op == "total_ms":
            return {"total_ms": f"{_trace.total_ms:.3f}"}

        if op == "mark_finished":
            _trace.mark_finished()
            return {"ok": True}

        if op == "server_timing":
            return {"header": _trace.server_timing()}

        if op == "log":
            _cap.messages.clear()
            _trace.log()
            return {"log": _cap.messages[-1] if _cap.messages else None}

        return {"error": "unknown_op"}
    finally:
        rt.time.monotonic = _orig_mono  # type: ignore[assignment]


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

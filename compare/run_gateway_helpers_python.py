#!/usr/bin/env python3
"""Differential parity runner executing the 4 UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/branding.py
  - reference/python/gateway_pkg/service/openai_input.py
  - reference/python/gateway_pkg/service/chat_completion/fallback_errors.py
  - reference/python/gateway_pkg/service/logging_ring.py
"""
from __future__ import annotations

import importlib.util
import json
import logging
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SVC_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service"


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, SVC_DIR / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


branding = _load("branding_ref", "branding.py")
openai_input = _load("openai_input_ref", "openai_input.py")
fallback_errors = _load("fallback_errors_ref", "chat_completion/fallback_errors.py")
logging_ring = _load("logging_ring_ref", "logging_ring.py")


def _safe_stream_err(raw: str) -> str:
    s = (raw or "").strip()
    return s if s else "Upstream stream failed"


def main() -> None:
    ring = logging_ring.RingBufferLogHandler(maxlen=1000)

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

        if op == "engine_hint":
            out = {"hint": branding.engine_hint(*list(req.get("candidates") or []))}
        elif op == "build_brand":
            b = branding.build_brand(
                str(req.get("channel", "")),
                str(req.get("provider", "")),
                str(req.get("model", "")),
                paid=bool(req.get("paid", False)),
            )
            out = {
                "channel": b["channel"],
                "engine": b["engine"],
                "tier": b["tier"],
                "label": b["label"],
            }
        elif op == "normalize_inputs":
            try:
                items = openai_input.normalize_text_inputs(req.get("inputs"))
                out = {"ok": True, "items": items}
            except ValueError as exc:
                out = {"ok": False, "error": str(exc)}
        elif op == "sanitize_tried":
            out = {
                "providers": fallback_errors.sanitize_tried_providers(
                    req.get("providers") or [],
                    limit=int(req.get("limit", 12)),
                )
            }
        elif op == "stream_fail":
            out = {
                "error": fallback_errors.format_stream_failure_error(
                    started=bool(req.get("started", False)),
                    stream_quota_err=str(req.get("stream_quota_err", "")),
                    last_stream_err=str(req.get("last_stream_err", "")),
                    tried_providers=req.get("tried") or [],
                    safe_stream_error=_safe_stream_err,
                )
            }
        elif op == "nonstream_fail":
            out = {
                "detail": fallback_errors.format_nonstream_fallback_detail(
                    has_image=bool(req.get("has_image", False)),
                    saw_429=bool(req.get("saw_429", False)),
                    tried_providers=req.get("tried") or [],
                    relay_failure_detail=str(req.get("relay_failure_detail", "")),
                )
            }
        elif op == "extract_choice":
            out = {"text": fallback_errors.extract_choice_text(req.get("data") or {})}
        elif op == "ring_new":
            ring = logging_ring.RingBufferLogHandler(maxlen=int(req.get("maxlen", 1000)))
            out = {"ok": True}
        elif op == "ring_emit":
            ms = int(req.get("created_ms", 0))
            lvl = str(req.get("level", "INFO"))
            name = str(req.get("name", "app"))
            msg = str(req.get("message", ""))
            rnd = str(req.get("rand_hex4", "abcd"))
            ring._urandom = lambda _n, _r=rnd: bytes.fromhex(_r)
            rec = logging.LogRecord(
                name=name,
                level=getattr(logging, lvl.upper(), logging.INFO),
                pathname="",
                lineno=0,
                msg=msg,
                args=(),
                exc_info=None,
            )
            rec.levelname = lvl
            rec.created = ms / 1000.0
            ring.emit(rec)
            out = {"ok": True}
        elif op == "ring_get":
            logs = ring.get_logs(
                limit=int(req.get("limit", 100)),
                level=str(req.get("level", "")) or None,
                search=str(req.get("search", "")) or None,
            )
            out = {
                "logs": [
                    {
                        "id": e["id"],
                        "level": e["level"],
                        "name": e["name"],
                        "message": e["message"],
                    }
                    for e in logs
                ]
            }

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

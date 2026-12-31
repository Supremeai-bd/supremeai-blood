#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/key_type_policy.py

Stdlib-only; writes each `load` catalog to a temp file and points
`SUPREMEAI_API_KEY_TYPES_PATH` at it, plus injects a minimal `fastapi.HTTPException`.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import pathlib
import sys
import tempfile
import types
from typing import Any

logging.disable(logging.CRITICAL)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "key_type_policy.py"


class _HTTPException(Exception):
    def __init__(self, status_code: int, detail: str = "") -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


if "fastapi" not in sys.modules:
    fa = types.ModuleType("fastapi")
    fa.HTTPException = _HTTPException  # type: ignore[attr-defined]
    sys.modules["fastapi"] = fa

_spec = importlib.util.spec_from_file_location("key_type_policy_ref", MOD_PATH)
assert _spec and _spec.loader
ktp = importlib.util.module_from_spec(_spec)
sys.modules["key_type_policy_ref"] = ktp
_spec.loader.exec_module(ktp)


class _State:
    def __init__(self, api_key_auth: dict[str, Any] | None) -> None:
        self.api_key_auth = api_key_auth


class _Req:
    def __init__(self, key_type: str | None) -> None:
        self.state = _State({"key_type": key_type} if key_type is not None else None)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        cat_path = pathlib.Path(tmpdir) / "api_key_types.json"
        os.environ["SUPREMEAI_API_KEY_TYPES_PATH"] = str(cat_path)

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
            if op == "load":
                raw = str(req.get("raw", ""))
                cat_path.write_text(raw, encoding="utf-8")
                ktp._CATALOG = None
                ktp._CATALOG_MTIME = -1.0
                try:
                    ktp.load_catalog(force=True)
                    out: Any = {"ok": True, "types": ktp.catalog_types()}
                except json.JSONDecodeError:
                    out = {"ok": False, "error": "bad_json"}
                except ValueError as exc:
                    out = {"ok": False, "error": str(exc)}
            elif op == "allowed_models":
                kt = req.get("key_type")
                rec = {"key_type": kt} if kt is not None else None
                res = ktp.allowed_models_for(rec)
                out = {"allowed": None if res is None else sorted(res)}
            elif op == "enforce":
                kt = req.get("key_type")
                r = _Req(kt if isinstance(kt, str) else None)
                body_is_dict = bool(req.get("body_is_dict", True))
                body: Any = (
                    {
                        "model": str(req.get("model", "")),
                        "_tool_iteration": bool(req.get("tool_iteration", False)),
                    }
                    if body_is_dict
                    else None
                )
                try:
                    ktp.enforce_model_permission(r, body)
                    out = {"allowed": True, "status": 200}
                except _HTTPException as exc:
                    out = {"allowed": False, "status": exc.status_code, "detail": exc.detail}
            elif op == "filter_models":
                kt = req.get("key_type")
                rec = {"key_type": kt} if kt is not None else None
                models = [{"id": m} for m in (req.get("models") or [])]
                kept = ktp.filter_models_list(rec, models)
                out = {"ids": [str(m.get("id")) for m in kept]}
            elif op == "default_rl":
                kt = req.get("key_type")
                out = {"rate_limit": ktp.default_rate_limit(kt if isinstance(kt, str) else None)}
            elif op == "admin_summary":
                out = ktp.admin_summary()
            else:
                out = {"error": "unknown_op"}

            print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

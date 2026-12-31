#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/providers/web_engines.py

Stdlib-only; reads JSON-lines from stdin, emits compact JSON-lines to stdout.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "providers" / "web_engines.py"

spec = importlib.util.spec_from_file_location("web_engines_ref", MOD_PATH)
assert spec and spec.loader
we = importlib.util.module_from_spec(spec)
sys.modules["web_engines_ref"] = we
spec.loader.exec_module(we)


def handle(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    env = {str(k): str(v) for k, v in (req.get("env") or {}).items()}

    if op == "normalize":
        return {"base": we.normalize_web_base_url(str(req.get("raw", "")))}

    if op == "resolve":
        try:
            tr, rej = we.resolve_transport(env)
            return {"transport": tr.as_dict(), "rejected": rej}
        except ValueError:
            return {"exc": "ValueError"}

    if op == "report":
        try:
            return we.transport_report(env)
        except ValueError:
            return {"exc": "ValueError"}

    if op == "provider_config":
        try:
            cfg = we.provider_config(str(req.get("provider", "")), env)
            return {"config": cfg}
        except ValueError:
            return {"exc": "ValueError"}

    if op == "provider_configs":
        try:
            return {"configs": we.provider_configs(env)}
        except ValueError:
            return {"exc": "ValueError"}

    if op == "is_web_engine":
        return {"is_web": we.is_web_engine(str(req.get("provider", "")))}

    if op == "cookie_engines":
        return {"providers": list(we.engines_requiring_cookie())}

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

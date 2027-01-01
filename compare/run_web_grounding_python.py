#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/web_grounding.py
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import types
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GW_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg"

for pkg in ("service", "gateway", "gateway.service"):
    m = types.ModuleType(pkg)
    m.__path__ = []  # type: ignore[attr-defined]
    sys.modules[pkg] = m

ttl_spec = importlib.util.spec_from_file_location("gateway.service.ttl_cache", GW_DIR / "service" / "ttl_cache.py")
assert ttl_spec and ttl_spec.loader
ttl_mod = importlib.util.module_from_spec(ttl_spec)
sys.modules["gateway.service.ttl_cache"] = ttl_mod
sys.modules["service.ttl_cache"] = ttl_mod
ttl_spec.loader.exec_module(ttl_mod)

wg_spec = importlib.util.spec_from_file_location("gateway.service.web_grounding", GW_DIR / "service" / "web_grounding.py")
assert wg_spec and wg_spec.loader
wg = importlib.util.module_from_spec(wg_spec)
sys.modules["gateway.service.web_grounding"] = wg
wg_spec.loader.exec_module(wg)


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
        out: Any = {"error": "unknown_op"}

        if op == "classify_query":
            out = {"class": wg.classify_query(str(req.get("text", "")))}
        elif op == "route_sources":
            out = wg.route_sources(str(req.get("text", "")))
        elif op == "rank_results":
            ranked = wg.rank_results(req.get("results") or [])
            out = {"titles": [str((r or {}).get("title") or "") for r in ranked]}
        elif op == "detect_web_need":
            out = {"need": wg.detect_web_need(req.get("messages") or [])}
        elif op == "last_user_query":
            out = {"query": wg._last_user_query(req.get("messages") or [])}
        elif op == "format_web_results":
            out = {"text": wg.format_web_results(req.get("results") or [])}

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

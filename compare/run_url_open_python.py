#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/url_open.py
  - reference/python/gateway_pkg/config/network-policy.json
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

net_policy = json.loads((GW_DIR / "config" / "network-policy.json").read_text(encoding="utf-8"))
core_mod = types.ModuleType("core")
core_plug = types.ModuleType("core.plugins")
core_mcp = types.ModuleType("core.plugins.mcp_security")
core_mcp.load_network_policy = lambda: net_policy  # type: ignore[attr-defined]
sys.modules["core"] = core_mod
sys.modules["core.plugins"] = core_plug
sys.modules["core.plugins.mcp_security"] = core_mcp

for pkg in ("service", "gateway", "gateway.service"):
    m = types.ModuleType(pkg)
    m.__path__ = []  # type: ignore[attr-defined]
    sys.modules[pkg] = m

ttl_spec = importlib.util.spec_from_file_location("service.ttl_cache", GW_DIR / "service" / "ttl_cache.py")
assert ttl_spec and ttl_spec.loader
ttl_mod = importlib.util.module_from_spec(ttl_spec)
sys.modules["service.ttl_cache"] = ttl_mod
sys.modules["gateway.service.ttl_cache"] = ttl_mod
ttl_spec.loader.exec_module(ttl_mod)

uo_spec = importlib.util.spec_from_file_location("gateway.service.url_open", GW_DIR / "service" / "url_open.py")
assert uo_spec and uo_spec.loader
url_open = importlib.util.module_from_spec(uo_spec)
sys.modules["gateway.service.url_open"] = url_open
uo_spec.loader.exec_module(url_open)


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

        if op == "looks_internal":
            out = {"internal": url_open._looks_internal(str(req.get("host", "")))}
        elif op == "extract_url":
            try:
                u = url_open.extract_url(req.get("messages") or [])
                out = {"url": u}
            except ValueError:
                out = {"exc": "ValueError"}
        elif op == "format_content":
            out = {"text": url_open.format_url_content(req.get("result") or {})}

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

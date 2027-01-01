#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/prompt_injection.py
  - reference/python/gateway_pkg/service/moderation.py
  - reference/python/gateway_pkg/service/openai_input.py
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

for pkg in ("core", "core.security", "gateway", "gateway.service"):
    m = types.ModuleType(pkg)
    m.__path__ = []  # type: ignore[attr-defined]
    sys.modules[pkg] = m


def _load(modname: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(modname, path)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules[modname] = m
    spec.loader.exec_module(m)
    return m


pi = _load("core.security.prompt_injection", GW_DIR / "service" / "prompt_injection.py")
_load("gateway.service.openai_input", GW_DIR / "service" / "openai_input.py")
mod = _load("gateway.service.moderation", GW_DIR / "service" / "moderation.py")


def _fmt4(x: float) -> str:
    return f"{x:.4f}"


def _shape_mod(r: dict[str, Any]) -> dict[str, Any]:
    cats = r["categories"]
    scs = r["category_scores"]
    return {
        "flagged": bool(r["flagged"]),
        "categories": {k: bool(cats[k]) for k in mod.CATEGORIES},
        "scores": {k: _fmt4(float(scs[k])) for k in mod.CATEGORIES},
    }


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

        if op == "detect_injection":
            thr = float(req.get("threshold", 0.3))
            r = pi.detect_injection(str(req.get("text", "")), threshold=thr)
            out = {
                "is_injection": bool(r.is_injection),
                "score": _fmt4(float(r.score)),
                "matched": list(r.matched),
                "sanitized": r.sanitized,
            }
        elif op == "moderate_text":
            out = _shape_mod(mod.moderate_text(str(req.get("text", ""))))
        elif op == "moderate_inputs":
            try:
                res = mod.moderate_inputs(req.get("input"))
                out = {"ok": True, "results": [_shape_mod(r) for r in res]}
            except ValueError as exc:
                out = {"ok": False, "error": str(exc)}

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

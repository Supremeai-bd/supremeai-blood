"""Python reference runner for `reference/python/gateway_pkg/tool_pruner.py`.

Reads JSON-lines ops from stdin and emits compact JSON lines on stdout matching
`tool_pruner_harness.blood`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "tool_pruner.py"

spec = importlib.util.spec_from_file_location("gateway_tool_pruner_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
tp = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tp
spec.loader.exec_module(tp)


def _make_tools(raw_tools: list[dict[str, Any]]) -> list[Any]:
    return [
        tp.ToolSchema(
            name=str(t.get("name", "")),
            description=str(t.get("description", "")),
            tokens=int(t.get("tokens", 0)),
        )
        for t in raw_tools
    ]


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")

    if op == "clear_cache":
        tp.clear_cache()
        return {"cache_len": len(tp._CACHE)}

    if op == "cache_key":
        query = str(req.get("query", ""))
        tools = _make_tools(req.get("tools", []))
        thresh = max(0.0, min(1.0, float(req.get("threshold", 0.45))))
        return {"key": tp._cache_key(query, tools, thresh)}

    if op == "unigrams":
        return {"tokens": tp._unigrams(str(req.get("text", "")))}

    if op == "route_tools":
        query = str(req.get("query", ""))
        tools = _make_tools(req.get("tools", []))
        thresh = float(req.get("threshold", 0.45))
        use_cache = bool(req.get("use_cache", True))
        res = tp.route_tools(query, tools, threshold=thresh, use_cache=use_cache)
        red = round(res.reduction_pct, 6)
        if red == 0.0:
            red = 0.0
        return {
            "retained": [t.name for t in res.retained],
            "pruned": [t.name for t in res.pruned],
            "threshold": res.threshold,
            "query_tokens": res.query_tokens,
            "retained_tokens": res.retained_tokens,
            "original_tokens": res.original_tokens,
            "reduction_pct": red,
            "cache_len": len(tp._CACHE),
        }

    return {"error": "unknown_op"}


def main() -> None:
    tp.clear_cache()
    out: list[str] = []
    for raw in sys.stdin:
        line = raw.rstrip("\r\n")
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            out.append('{"error":"bad_json"}')
            continue
        out.append(json.dumps(_dispatch(req), separators=(",", ":"), ensure_ascii=False))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))


if __name__ == "__main__":
    main()

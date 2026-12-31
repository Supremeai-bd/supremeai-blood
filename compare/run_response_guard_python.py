"""Python reference runner for `reference/python/gateway_pkg/response_guard.py`."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "response_guard.py"

spec = importlib.util.spec_from_file_location("gateway_response_guard_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
rg = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rg
spec.loader.exec_module(rg)


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    if op == "purge_identity_bleed":
        return {"text": rg.purge_identity_bleed(req.get("text"))}
    if op == "is_stub_content":
        return {"stub": rg.is_stub_content(req.get("text"))}
    if op == "is_degenerate_repetition":
        return {"degen": rg.is_degenerate_repetition(req.get("text"), tail_chars=req.get("tail_chars"))}
    if op == "repair_markdown":
        return {"text": rg.repair_markdown(req.get("text"))}
    if op == "sanitize_response":
        raw = str(req.get("value_json", "null"))
        try:
            val = json.loads(raw)
        except Exception:
            return {"out_json": None}
        res = rg.sanitize_response(val)
        if res is None:
            return {"out_json": None}
        return {"out_json": json.dumps(res, separators=(",", ":"), ensure_ascii=False)}
    return {"error": "unknown_op"}


def main() -> None:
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

"""Python reference runner for `reference/python/gateway_pkg/service/stream_sanitizer.py`."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "service" / "stream_sanitizer.py"

spec = importlib.util.spec_from_file_location("gateway_stream_sanitizer_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
ss = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ss
spec.loader.exec_module(ss)


def _res_dict(r: Any) -> dict[str, Any]:
    return {
        "text": r.text,
        "stripped_cushion": bool(r.stripped_cushion),
        "stripped_apology": bool(r.stripped_apology),
        "pivot_applied": bool(r.pivot_applied),
        "cot_preserved": bool(r.cot_preserved),
    }


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    if op == "floor_char_boundary":
        return {"idx": ss.floor_char_boundary(str(req.get("s", "")), int(req.get("max_bytes", 0)))}
    if op == "safe_prefix_window":
        return {"prefix": ss.safe_prefix_window(str(req.get("buf", "")), int(req.get("max_bytes", 0)))}
    if op == "sanitize_phase1":
        return _res_dict(ss.sanitize_phase1(str(req.get("text", ""))))
    if op == "sanitize_phase2":
        txt, piv = ss.sanitize_phase2(str(req.get("chunk", "")))
        return {"text": txt, "pivot_applied": bool(piv)}
    if op == "sanitize_stream":
        return _res_dict(ss.sanitize_stream(str(req.get("text", ""))))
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

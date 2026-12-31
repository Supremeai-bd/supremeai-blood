"""Python reference runner for `reference/python/gateway_pkg/trivial_input.py`."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "trivial_input.py"

spec = importlib.util.spec_from_file_location("gateway_trivial_input_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
ti = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ti
spec.loader.exec_module(ti)


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    if op == "normalise":
        return {"norm": ti._normalise(str(req.get("text", "")))}
    if op == "classify":
        return {"kind": ti._classify(str(req.get("prompt", "")))}
    if op == "trivial_reply":
        raw = str(req.get("body_json", "{}"))
        try:
            body = json.loads(raw)
        except Exception:
            return {"reply_json": None}
        res = ti.trivial_reply(body)
        if res is None:
            return {"reply_json": None}
        return {"reply_json": json.dumps(res, separators=(",", ":"), ensure_ascii=False)}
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

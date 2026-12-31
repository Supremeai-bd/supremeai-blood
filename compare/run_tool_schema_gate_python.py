"""Python reference runner for `reference/python/gateway_pkg/service/tool_schema_gate.py`."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "service" / "tool_schema_gate.py"

spec = importlib.util.spec_from_file_location("gateway_tool_schema_gate_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
tsg = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tsg
spec.loader.exec_module(tsg)


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    if req.get("op") == "validate":
        params = json.loads(str(req.get("params_json", "null")))
        args = json.loads(str(req.get("args_json", "null")))
        return {"err": tsg.validate_tool_arguments(params, args)}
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

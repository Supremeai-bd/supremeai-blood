#!/usr/bin/env python3
"""Reference Python runner for M54 openapi_validator parity suite."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "reference" / "python" / "gateway_pkg" / "scripts" / "validate_gateway_openapi.py"


def _load_mod():
    spec = importlib.util.spec_from_file_location("validate_gateway_openapi", str(SRC))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_gateway_openapi"] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    mod = _load_mod()
    out = []
    with tempfile.TemporaryDirectory() as td:
        tmp_spec = Path(td) / "openapi.json"
        mod.ROOT = Path(td)
        mod.SPEC = tmp_spec
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            req = json.loads(line)
            op = req["op"]
            if op == "operations":
                ops = mod.operations(req["schema"])
                items = [
                    {"method": m, "operationId": oid, "path": p}
                    for (p, m), oid in sorted(ops.items())
                ]
                out.append(json.dumps({"count": len(items), "ops": items}, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
            elif op == "compare":
                live = req["live"]
                comm = req["committed"]
                tmp_spec.write_text(json.dumps(comm), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    exit_code = mod.compare_with_committed(live)
                live_ops = mod.operations(live)
                comm_ops = mod.operations(comm)
                missing = [[p, m] for p, m in sorted(set(live_ops) - set(comm_ops))]
                stale = [[p, m] for p, m in sorted(set(comm_ops) - set(live_ops))]
                renamed = [[p, m] for p, m in sorted(set(live_ops) & set(comm_ops)) if live_ops[(p, m)] != comm_ops[(p, m)]]
                out.append(json.dumps(
                    {
                        "committed_count": len(comm_ops),
                        "exit_code": exit_code,
                        "live_count": len(live_ops),
                        "min_ops_ok": len(live_ops) >= 50,
                        "missing": missing,
                        "renamed": renamed,
                        "stale": stale,
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                    ensure_ascii=False,
                ))
            else:
                raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

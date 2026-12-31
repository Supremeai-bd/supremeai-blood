"""Python reference runner for `reference/python/gateway_pkg/service/adaptive_routing.py`."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "service" / "adaptive_routing.py"

spec = importlib.util.spec_from_file_location("gateway_adaptive_routing_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
ar = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ar
spec.loader.exec_module(ar)


def _snap(d: dict[str, Any]) -> Any:
    return ar.RouteSnapshot(
        name=str(d.get("name", "")),
        available=bool(d.get("available", True)),
        latency_ms=float(d.get("latency_ms", 0.0)),
        remaining=d.get("remaining"),
        limit=d.get("limit"),
        failures=int(d.get("failures", 0)),
    )


def _fmt6(x: float) -> str:
    return f"{x:.6f}"


def main() -> None:
    states: dict[str, Any] = {}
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
        op = req.get("op", "")
        if op == "split_key_members":
            res: dict[str, Any] = {"parts": ar.split_key_members(str(req.get("raw", "")))}
        elif op == "is_valid_secret":
            res = {"valid": ar.is_valid_secret(str(req.get("value", "")))}
        elif op == "is_shared_pool_key_env":
            res = {"shared": ar.is_shared_pool_key_env(str(req.get("env_name", "")))}
        elif op == "route_score":
            sc = ar.route_score(_snap(req), latency_target_ms=float(req.get("latency_target_ms", 1000.0)))
            res = {"score": None if math.isinf(sc) else _fmt6(sc)}
        elif op == "choose_route":
            snaps = [_snap(item) for item in (req.get("routes") or [])]
            res = {"chosen": ar.choose_route(snaps)}
        elif op == "state_init":
            name = str(req.get("name", ""))
            states[name] = ar.RouteState(
                name=name,
                latency_ms=float(req.get("latency_ms", 0.0)),
                failures=int(req.get("failures", 0)),
                remaining=req.get("remaining"),
                limit=req.get("limit"),
            )
            res = {"ok": True}
        elif op == "state_record":
            name = str(req.get("name", ""))
            st = states.get(name)
            if st is None:
                res = {"error": "missing_state"}
            else:
                st.record(
                    float(req.get("latency_ms", 0.0)),
                    bool(req.get("success", True)),
                    remaining=req.get("remaining"),
                )
                snap = st.snapshot(available=bool(req.get("available", True)))
                sc = ar.route_score(snap, latency_target_ms=1000.0)
                res = {
                    "latency_ms": _fmt6(st.latency_ms),
                    "failures": st.failures,
                    "remaining": st.remaining,
                    "snap_available": snap.available,
                    "score": None if math.isinf(sc) else _fmt6(sc),
                }
        else:
            res = {"error": "unknown_op"}
        out.append(json.dumps(res, separators=(",", ":"), ensure_ascii=False))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))


if __name__ == "__main__":
    main()

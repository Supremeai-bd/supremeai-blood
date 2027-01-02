#!/usr/bin/env python3
"""Reference Python runner for M45 key_pool parity suite."""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import sys
import time
import types
from pathlib import Path

logging.disable(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_modules():
    for pkg in ("gateway", "gateway.service", "gateway.service.providers"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    # Stub adapters module (only read inside FederationSquad.get_candidate_slots)
    adapters_stub = types.ModuleType("gateway.service.providers.adapters")
    adapters_stub.PROVIDER_CONFIGS = {}
    adapters_stub.eligible_chat_models = lambda provider, key, slot, vision=False: []
    sys.modules["gateway.service.providers.adapters"] = adapters_stub

    for name, rel, pkg in (
        ("gateway.service.adaptive_routing", "service/adaptive_routing.py", "gateway.service"),
        ("gateway.service.providers.web_engines", "service/providers/web_engines.py", "gateway.service.providers"),
        ("gateway.service.free_route_policy", "service/free_route_policy.py", "gateway.service"),
        ("gateway.service.pool", "service/pool.py", "gateway.service"),
    ):
        spec = importlib.util.spec_from_file_location(name, GW / rel)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = pkg
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return sys.modules["gateway.service.pool"], adapters_stub


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _fmt_slot(sl) -> dict:
    return {
        "name": sl.name,
        "healthy": sl.is_healthy,
        "recovering": sl.recovering,
        "injury_level": sl.injury_level,
        "total_calls": sl.total_calls,
        "total_errors": sl.total_errors,
        "consecutive_failures": sl.consecutive_failures,
        "cooldown_until": f"{sl.cooldown_until:.1f}",
        "ewma_latency_ms": f"{sl.ewma_latency_ms:.2f}",
        "ewma_first_token_ms": f"{sl.ewma_first_token_ms:.2f}",
        "rank_latency_ms": f"{sl.rank_latency_ms:.2f}",
        "remaining_free": sl.remaining_free,
        "preferred_model": sl.preferred_model,
    }


def _set_env(env: dict[str, str]) -> None:
    os.environ.clear()
    for k, v in env.items():
        if isinstance(v, str):
            os.environ[k] = v


def main() -> None:
    os.environ.clear()
    now_box = [1000.0]
    time.time = lambda: now_box[0]

    pool_mod, adapters_stub = _load_modules()
    sq = pool_mod.FederationSquad()

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")
        if "now" in req:
            now_box[0] = float(req["now"])

        if op == "injury_backoff":
            print(_dumps({"backoff": pool_mod.injury_backoff(int(req["level"]))}))
            continue

        if op == "primary_key_env":
            print(_dumps({"env": pool_mod.primary_key_env(req["provider"])}))
            continue

        if op == "configured_provider_key":
            _set_env(req.get("env", {}))
            print(_dumps({"key": pool_mod.configured_provider_key(req["provider"])}))
            continue

        if op == "discover_env_keys":
            _set_env(req.get("env", {}))
            prov = req["provider"]
            prefixes = pool_mod.FederationSquad.PREFIX_MAP.get(prov, [])
            found = pool_mod._discover_env_keys(prov, prefixes)
            print(_dumps([{"name": n, "key": k} for n, k in found]))
            continue

        if op == "squad_reload":
            _set_env(req.get("env", {}))
            sq = pool_mod.FederationSquad()
            st = sq.stats()
            print(_dumps({
                "total_providers": st["total_providers"],
                "total_keys": st["total_keys"],
                "total_healthy_keys": st["total_healthy_keys"],
            }))
            continue

        if op == "pool_next_key":
            p = sq.pools.get(req["provider"])
            sl = p.get_next_key() if p else None
            print(_dumps({"name": sl.name if sl else None}))
            continue

        if op == "report_success":
            p = sq.pools.get(req["provider"])
            sl = next((s for s in p.slots if s.name == req["slot"]), None) if p else None
            if sl is None:
                print(_dumps({"error": "slot_not_found"}))
            else:
                p.report_success(sl, float(req.get("latency_ms", 0.0)), first_token_ms=req.get("first_token_ms"))
                print(_dumps(_fmt_slot(sl)))
            continue

        if op == "report_injury":
            p = sq.pools.get(req["provider"])
            sl = next((s for s in p.slots if s.name == req["slot"]), None) if p else None
            if sl is None:
                print(_dumps({"error": "slot_not_found"}))
            else:
                p.report_injury(sl, int(req["status_code"]), float(req.get("latency_ms", 0.0)), ceiling_s=req.get("ceiling_s"))
                print(_dumps(_fmt_slot(sl)))
            continue

        if op == "report_model_capability":
            p = sq.pools.get(req["provider"])
            sl = next((s for s in p.slots if s.name == req["slot"]), None) if p else None
            if sl is None:
                print(_dumps({"error": "slot_not_found"}))
            else:
                p.report_model_capability(sl, req["model"], bool(req["success"]), int(req.get("status_code", 200)))
                print(_dumps(_fmt_slot(sl)))
            continue

        if op == "squad_stats":
            st = sq.stats()
            active = {}
            for pname, pinfo in st["providers"].items():
                if pinfo["total"] > 0:
                    active[pname] = {
                        "total": pinfo["total"],
                        "healthy": pinfo["healthy"],
                        "cooling_down": pinfo["cooling_down"],
                        "recovering": pinfo["recovering"],
                        "avg_latency_ms": f"{pinfo['avg_latency_ms']:.2f}",
                        "remaining_free": pinfo["remaining_free"],
                        "benched_detail": pinfo["benched_detail"],
                    }
            print(_dumps({
                "total_providers": st["total_providers"],
                "total_keys": st["total_keys"],
                "total_healthy_keys": st["total_healthy_keys"],
                "active_providers": active,
            }))
            continue

        if op == "rank_candidates":
            approved = set(req.get("approved_slots", []))
            known = set(req.get("known_providers", []))
            adapters_stub.PROVIDER_CONFIGS = {k: {} for k in known}
            adapters_stub.eligible_chat_models = lambda provider, key, slot, vision=False: ["m"] if slot.name in approved else []
            os.environ["SUPREMEAI_FREE_ROUTE_FAIL_OPEN"] = req.get("fail_open", "")
            ranked = sq.get_candidate_slots(req.get("preferred_provider") or None)
            print(_dumps([{"provider": pr, "slot": sl.name, "recovering": sl.recovering} for pr, sl in ranked]))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

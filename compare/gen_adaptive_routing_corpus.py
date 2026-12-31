"""Deterministic corpus generator for `adaptive_routing` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "adaptive_routing.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. split_key_members
    for raw in [
        "",
        "single-key",
        " 'a', \"b\" , c ",
        "\"'k1','k2'\"",
        "  a , , b  ",
        "\"k1\", 'k2', \"k3\"",
    ]:
        ops.append({"op": "split_key_members", "raw": raw})

    # 2. is_valid_secret (including UB-111 dead short placeholders + x* + all-x)
    for v in [
        "", "short77", "dummy", "unset", "none", "null",
        "placeholder", "PLACEHOLDER", "changeme", "undefined",
        "xxxxxxxx", "XXXXXXXXXX", "x*12345678", "X*real_looking",
        "12345678", "gsk_valid_secret_999", "বাংলা_কী_১২৩",
    ]:
        ops.append({"op": "is_valid_secret", "value": v})

    # 3. is_shared_pool_key_env
    for e in [
        "", "GROQ_API_KEY", "GROQ_API_KEY_1", "GROQ_API_KEY_MODEL",
        "GROQ_BASE_URL", "OPENAI_URL", "GROQ_API_KEY_DEPLOYMENT_MONITOR",
        "gemini_api_key_monitor", "openrouter_key_2",
    ]:
        ops.append({"op": "is_shared_pool_key_env", "env_name": e})

    # 4. route_score matrix
    score_cases = [
        {"name": "down", "available": False, "latency_ms": 100.0, "remaining": 10, "limit": 10, "failures": 0},
        {"name": "unknown", "available": True, "latency_ms": 0.0, "remaining": None, "limit": None, "failures": 0},
        {"name": "full_fast", "available": True, "latency_ms": 200.0, "remaining": 100, "limit": 100, "failures": 0},
        {"name": "half_slow", "available": True, "latency_ms": 2000.0, "remaining": 50, "limit": 100, "failures": 1},
        {"name": "over_quota", "available": True, "latency_ms": 500.0, "remaining": 150, "limit": 100, "failures": 0},
        {"name": "neg_quota", "available": True, "latency_ms": 500.0, "remaining": -5, "limit": 100, "failures": 0},
        {"name": "zero_limit", "available": True, "latency_ms": 500.0, "remaining": 5, "limit": 0, "failures": 0},
        {"name": "max_pen", "available": True, "latency_ms": 300.0, "remaining": 80, "limit": 100, "failures": 10},
        {"name": "neg_fail", "available": True, "latency_ms": 300.0, "remaining": 80, "limit": 100, "failures": -3},
        {"name": "custom_tgt", "available": True, "latency_ms": 1500.0, "remaining": 40, "limit": 100, "failures": 2, "latency_target_ms": 1500.0},
    ]
    for sc in score_cases:
        ops.append({"op": "route_score", **sc})

    # 5. choose_route (empty, all down, clear winner, UB-111(b) tie-break)
    ops.append({"op": "choose_route", "routes": []})
    ops.append({"op": "choose_route", "routes": [{"name": "a", "available": False}, {"name": "b", "available": False}]})
    ops.append({"op": "choose_route", "routes": [
        {"name": "alpha", "available": True, "latency_ms": 0.0},
        {"name": "zeta", "available": True, "latency_ms": 0.0},
        {"name": "middle", "available": True, "latency_ms": 0.0},
    ]})
    ops.append({"op": "choose_route", "routes": [
        {"name": "slow_rich", "available": True, "latency_ms": 2000.0, "remaining": 90, "limit": 100, "failures": 0},
        {"name": "fast_poor", "available": True, "latency_ms": 100.0, "remaining": 10, "limit": 100, "failures": 0},
        {"name": "flapping", "available": True, "latency_ms": 100.0, "remaining": 95, "limit": 100, "failures": 6},
    ]})

    # 6. Stateful RouteState EWMA + failure reset + remaining decrement/override
    ops.append({"op": "state_init", "name": "groq-a", "latency_ms": 0.0, "failures": 0, "remaining": 3, "limit": 10})
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 400.0, "success": True})
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 1000.0, "success": True})
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 0.0, "success": False})
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 800.0, "success": True})  # remaining hits 0 -> snap_available=False!
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 300.0, "success": True, "remaining": 5})  # override remaining!
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 200.0, "success": True, "remaining": -4}) # clamped to 0!
    ops.append({"op": "state_record", "name": "groq-a", "latency_ms": 200.0, "success": True, "remaining": 7, "available": False})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

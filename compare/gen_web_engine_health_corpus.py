#!/usr/bin/env python3
"""Deterministic corpus generator for M26 `web_engine_health` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "web_engine_health.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. engine_providers (composition with web_engines)
    rows.append({"op": "engine_providers"})

    # 2. parse_engine_latency (valid, negative/zero, non-dict, strings, bool True UB-119a, inf, nan, overwrite)
    rows.append({"op": "parse_latency", "doc": None})
    rows.append({"op": "parse_latency", "doc": []})
    rows.append({"op": "parse_latency", "doc": {"data": "not-a-list"}})
    rows.append(
        {
            "op": "parse_latency",
            "doc": {
                "data": [
                    "not-a-dict",
                    {"id": "", "latency_ms": 100},
                    {"id": 123, "latency_ms": 100},
                    {"id": "duck", "latency_ms": 412.35},
                    {"id": "gemini-web", "latency_ms": " 1200.25 "},
                    {"id": "zero", "latency_ms": 0},
                    {"id": "neg", "latency_ms": -12.5},
                    {"id": "bad", "latency_ms": "oops"},
                    {"id": "none", "latency_ms": None},
                    {"id": "nan", "latency_ms": "nan"},
                    # UB-119(a): bool True -> 1.0 ms; bool False -> 0.0 (dropped); "inf" -> inf
                    {"id": "bool_t", "latency_ms": True},
                    {"id": "bool_f", "latency_ms": False},
                    {"id": "inf_str", "latency_ms": "inf"},
                    # Duplicate id overwrites earlier value in place
                    {"id": "duck", "latency_ms": 388.45},
                ]
            },
        }
    )

    # 3. seed_latency: seeds only slots with ewma_latency_ms <= 0.0, preserves measured slots
    base_slots = [
        {"provider": "claude_web", "name": "c1", "ewma_latency_ms": 0.0, "cooldown_until": 0.0},
        {"provider": "claude_web", "name": "c2", "ewma_latency_ms": 950.0, "cooldown_until": 0.0},
        {"provider": "chatgpt_web", "name": "g1", "ewma_latency_ms": -1.0, "cooldown_until": 0.0},
        {"provider": "gemini_v0_web", "name": "gv1", "ewma_latency_ms": 0.0, "cooldown_until": 0.0},
        {"provider": "ghost_gemini", "name": "gg1", "ewma_latency_ms": 0.0, "cooldown_until": 50.0},
        {"provider": "web_session", "name": "ws1", "ewma_latency_ms": 0.0, "cooldown_until": 0.0},
        {"provider": "groq", "name": "q1", "ewma_latency_ms": 0.0, "cooldown_until": 0.0},
    ]
    rows.append({"op": "reset", "slots": base_slots})
    rows.append({"op": "seed_latency", "has_squad": False, "latencies": {"duck": 400.0}})
    rows.append({"op": "seed_latency", "has_squad": True, "latencies": {}})
    rows.append({"op": "seed_latency", "has_squad": True, "latencies": {"duck": 388.4, "unknown_eng": 99.0}})
    # Second pass: c1/g1 already seeded -> 0 seeded for duck, 3 seeded for gemini-web
    rows.append({"op": "seed_latency", "has_squad": True, "latencies": {"duck": 200.0, "gemini-web": 1150.5}})

    # 4. parse_session_states: disabled wins over state, case-sensitivity, unknown values ignored
    rows.append({"op": "parse_sessions", "doc": None})
    rows.append({"op": "parse_sessions", "doc": {"sessions": "bad"}})
    rows.append(
        {
            "op": "parse_sessions",
            "doc": {
                "sessions": {
                    "duck": {"state": "OK", "disabled": False},
                    "gemini-web": {"state": "EXPIRED", "disabled": True},
                    "eng_chal": {"state": "CHALLENGED"},
                    "eng_unk": {"state": "UNKNOWN"},
                    "eng_exp": {"state": "EXPIRED", "disabled": "true"},
                    "eng_bad_state": {"state": "ok"},
                    "eng_other": {"state": "BROKEN"},
                    "eng_non_dict": "EXPIRED",
                }
            },
        }
    )

    # 5. apply_session_states full lifecycle:
    #    - empty states & has_squad=False are no-ops
    #    - DISABLED parks slots without cooling them; re-applying DISABLED is idempotent
    #    - external cooldown during park survives re-enable; untouched park restores `before`
    #    - UB-119(c): partial non-empty states omitting disabled engine silently unparks it
    #    - EXPIRED -> 403, CHALLENGED -> 429, OK/UNKNOWN -> 0 cooled, already cooled skipped
    rows.append({"op": "reset", "slots": base_slots})
    rows.append({"op": "apply_sessions", "has_squad": False, "states": {"duck": "DISABLED"}, "now": 100.0})
    rows.append({"op": "apply_sessions", "has_squad": True, "states": {}, "now": 100.0})
    # Park gemini-web (has gg1 cooldown_until=50.0, others 0.0) & cool duck with CHALLENGED (429)
    rows.append({"op": "apply_sessions", "states": {"gemini-web": "DISABLED", "duck": "CHALLENGED"}, "now": 100.0})
    # Re-apply at t=200: gemini-web already parked (keeps original before/park_until=1900.0), duck already cooled (0 newly cooled)
    rows.append({"op": "apply_sessions", "states": {"gemini-web": "DISABLED", "duck": "EXPIRED"}, "now": 200.0})
    # Empty states while parked -> does NOT release parks!
    rows.append({"op": "apply_sessions", "states": {}, "now": 250.0})
    # External auth cooldown lands on gemini_v0_web/gv1 (overrides 1900.0 -> 5000.0)
    rows.append({"op": "set_cooldown", "provider": "gemini_v0_web", "name": "gv1", "cooldown_until": 5000.0})
    # UB-119(c): partial report with ONLY duck=OK silently releases gemini-web!
    # gv1 keeps 5000.0 (modified), gg1 restores 50.0, ws1 restores 0.0!
    rows.append({"op": "apply_sessions", "states": {"duck": "OK"}, "now": 300.0})
    # Now at t=2000 (past duck's 1900.0 cooldown): EXPIRED cools duck (403) and gemini-web (403) except gv1 (5000.0 > 2000.0)!
    rows.append({"op": "apply_sessions", "states": {"duck": "EXPIRED", "gemini-web": "EXPIRED"}, "now": 2000.0})
    # UNKNOWN and OK never cool anything
    rows.append({"op": "apply_sessions", "states": {"duck": "UNKNOWN", "gemini-web": "OK"}, "now": 6000.0})
    # Disable a slot that ALREADY has cooldown_until > now + 1800 -> park_until = before, restore restores before
    rows.append({"op": "set_cooldown", "provider": "claude_web", "name": "c1", "cooldown_until": 9999.0})
    rows.append({"op": "apply_sessions", "states": {"duck": "DISABLED"}, "now": 6100.0})
    rows.append({"op": "apply_sessions", "states": {"duck": "OK"}, "now": 6200.0})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

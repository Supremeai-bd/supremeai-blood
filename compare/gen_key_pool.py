#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M45 key_pool parity suite."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "key_pool.txt"


def main() -> None:
    env_full = {
        "GROQ_API_KEY_1": "gsk_alpha_1111111111",
        "GROQ_API_KEY_2": "gsk_beta_2222222222",
        "GROQ_API_KEY_USER_PRIVATE": "gsk_excluded_private",
        "GEMINI_API_KEYS": "AIzaSy_pool_one_1111,AIzaSy_pool_two_2222",
        "CEREBRAS_API_KEY": "csk_fastest_99999999",
        "KILO_API_KEYSS": "kilo_double_s_secret1",
        "STEALTH_WEBHOOK_URL": "https://a.example,https://b.example",
        "STEALTH_WEBHOOK_URLS": "https://c.example,https://d.example",
        "SUPREMEAI_FREE_LIMIT_GROQ": "3",
        "FREE_TIER_LIMIT_CEREBRAS": "bad_int",
    }
    cases: list[dict] = [
        # injury_backoff
        {"op": "injury_backoff", "level": -1},
        {"op": "injury_backoff", "level": 0},
        {"op": "injury_backoff", "level": 1},
        {"op": "injury_backoff", "level": 2},
        {"op": "injury_backoff", "level": 3},
        {"op": "injury_backoff", "level": 4},
        {"op": "injury_backoff", "level": 10},
        # primary_key_env
        {"op": "primary_key_env", "provider": "groq"},
        {"op": "primary_key_env", "provider": "huggingface"},
        {"op": "primary_key_env", "provider": "gemini_v0_web"},
        {"op": "primary_key_env", "provider": "custom_x"},
        # configured_provider_key & discover_env_keys (incl. UB-172a/b)
        {"op": "discover_env_keys", "provider": "groq", "env": env_full},
        {"op": "discover_env_keys", "provider": "gemini", "env": env_full},
        {"op": "discover_env_keys", "provider": "kilo", "env": env_full},
        {"op": "discover_env_keys", "provider": "claude_web", "env": env_full},
        {"op": "configured_provider_key", "provider": "groq", "env": env_full},
        {"op": "configured_provider_key", "provider": "kilo", "env": env_full},
        {"op": "configured_provider_key", "provider": "mistral", "env": env_full},
        # Stateful squad lifecycle
        {"op": "squad_reload", "env": env_full, "now": 1000.0},
        {"op": "squad_stats", "now": 1000.0},
        {"op": "pool_next_key", "provider": "groq", "now": 1000.0},
        # Success updates EWMA latency, TTFT, remaining_free (UB-172c: total_calls stays 0)
        {"op": "report_success", "provider": "groq", "slot": "GROQ_API_KEY_1", "latency_ms": 90.0, "first_token_ms": 40.0, "now": 1001.0},
        {"op": "report_success", "provider": "groq", "slot": "GROQ_API_KEY_1", "latency_ms": 110.0, "first_token_ms": 50.0, "now": 1002.0},
        {"op": "pool_next_key", "provider": "groq", "now": 1002.0},
        # Injury escalation (1x, 2x, 4x, ceiling_s cap, 429 zeroes remaining_free, 402 2x auth)
        {"op": "report_injury", "provider": "groq", "slot": "GROQ_API_KEY_1", "status_code": 500, "latency_ms": 800.0, "now": 1010.0},
        {"op": "pool_next_key", "provider": "groq", "now": 1020.0},
        {"op": "squad_stats", "now": 1020.0},
        # At t=1050 GROQ_API_KEY_1 is off cooldown but recovering -> ranked strictly behind GROQ_API_KEY_2
        {"op": "pool_next_key", "provider": "groq", "now": 1050.0},
        {"op": "squad_stats", "now": 1050.0},
        # 2nd injury without success -> 2x backoff (60s)
        {"op": "report_injury", "provider": "groq", "slot": "GROQ_API_KEY_1", "status_code": 500, "latency_ms": 0.0, "now": 1050.0},
        # 3rd injury with 402 (1200 * 4 = 4800 capped at 3600)
        {"op": "report_injury", "provider": "groq", "slot": "GROQ_API_KEY_1", "status_code": 402, "latency_ms": 0.0, "now": 1200.0},
        # Custom ceiling_s cap
        {"op": "report_injury", "provider": "gemini", "slot": "GEMINI_API_KEYS_POOL_1", "status_code": 401, "latency_ms": 200.0, "ceiling_s": 120.0, "now": 1200.0},
        # 429 zeroes remaining_free on GROQ_API_KEY_2 -> pool has 0 healthy slots until GROQ_API_KEY_1 wakes at 4800
        {"op": "report_injury", "provider": "groq", "slot": "GROQ_API_KEY_2", "status_code": 429, "latency_ms": 50.0, "now": 1200.0},
        {"op": "pool_next_key", "provider": "groq", "now": 1300.0},
        # Model capability tracking
        {"op": "report_model_capability", "provider": "cerebras", "slot": "CEREBRAS_API_KEY", "model": " llama-3.3-70b ", "success": True, "status_code": 200, "now": 1300.0},
        {"op": "report_model_capability", "provider": "cerebras", "slot": "CEREBRAS_API_KEY", "model": "llama-3.3-70b", "success": False, "status_code": 404, "now": 1300.0},
        {"op": "report_model_capability", "provider": "cerebras", "slot": "CEREBRAS_API_KEY", "model": "qwen-32b", "success": True, "status_code": 200, "now": 1300.0},
        # Cross-provider candidate ranking (approved vs fail-open, recovering last)
        {
            "op": "rank_candidates",
            "preferred_provider": "auto",
            "approved_slots": ["CEREBRAS_API_KEY", "GEMINI_API_KEYS_POOL_2", "GEMINI_API_KEYS_POOL_1"],
            "known_providers": ["groq", "gemini", "cerebras", "kilo"],
            "fail_open": "0",
            "now": 1500.0,
        },
        {
            "op": "rank_candidates",
            "preferred_provider": "auto",
            "approved_slots": [],
            "known_providers": ["groq", "gemini", "cerebras", "kilo"],
            "fail_open": "1",
            "now": 5000.0,
        },
        {
            "op": "rank_candidates",
            "preferred_provider": "gemini",
            "approved_slots": ["GEMINI_API_KEYS_POOL_1", "GEMINI_API_KEYS_POOL_2"],
            "known_providers": ["gemini"],
            "fail_open": "0",
            "now": 1500.0,
        },
        # Success ends probation on GEMINI_API_KEYS_POOL_1
        {"op": "report_success", "provider": "gemini", "slot": "GEMINI_API_KEYS_POOL_1", "latency_ms": 80.0, "first_token_ms": 30.0, "now": 1500.0},
        {
            "op": "rank_candidates",
            "preferred_provider": "gemini",
            "approved_slots": ["GEMINI_API_KEYS_POOL_1", "GEMINI_API_KEYS_POOL_2"],
            "known_providers": ["gemini"],
            "fail_open": "0",
            "now": 1501.0,
        },
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

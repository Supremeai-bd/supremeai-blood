#!/usr/bin/env python3
"""Deterministic corpus generator for Phase 3.4 `core_limits_and_finops`."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "core_limits_and_finops.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. daily_limits_from_env + UB-191a tier lookup
    ops.append({"op": "daily_limits_from_env", "env": {}, "tier": "anonymous"})
    ops.append({"op": "daily_limits_from_env", "env": {}, "tier": "authenticated"})
    ops.append({"op": "daily_limits_from_env", "env": {}, "tier": "premium"})
    ops.append({"op": "daily_limits_from_env", "env": {}, "tier": "admin"})
    ops.append({"op": "daily_limits_from_env", "env": {}, "tier": "ADMIN"})
    ops.append({"op": "daily_limits_from_env", "env": {}, "tier": " premium "})
    ops.append({"op": "daily_limits_from_env", "env": {
        "SUPREMEAI_TIER_DAILY_LIMIT_ANONYMOUS": "1",
        "SUPREMEAI_TIER_DAILY_LIMIT_AUTHENTICATED": "10000000",
        "SUPREMEAI_TIER_DAILY_LIMIT_PREMIUM": "0",
        "SUPREMEAI_TIER_DAILY_LIMIT_ADMIN": "10000001",
    }, "tier": "premium"})
    ops.append({"op": "daily_limits_from_env", "env": {
        "SUPREMEAI_TIER_DAILY_LIMIT_ANONYMOUS": "not-an-int",
        "SUPREMEAI_TIER_DAILY_LIMIT_PREMIUM": "  +2500 ",
    }, "tier": "premium"})

    # 2. DailyCounter: boundary, cross-day pruning, same-day unbounded UB-191a
    ops.append({"op": "daily_counter_reset", "max_keys": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u1", "today": "2026-12-29", "limit": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u1", "today": "2026-12-29", "limit": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u1", "today": "2026-12-29", "limit": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u2", "today": "2026-12-30", "limit": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u3", "today": "2026-12-30", "limit": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u4", "today": "2026-12-30", "limit": 2})
    ops.append({"op": "daily_counter_hit", "user_id": "u5", "today": "2026-12-30", "limit": 2})

    # 3. SlidingWindowHits: window boundary, sweep at _MAX_KEYS, limit=0 orphan key UB-191a
    ops.append({"op": "sw_reset", "window": 10.0, "max_keys": 2})
    ops.append({"op": "sw_allow", "key": "a", "limit": 2, "now": 100.0})
    ops.append({"op": "sw_allow", "key": "a", "limit": 2, "now": 105.0})
    ops.append({"op": "sw_allow", "key": "a", "limit": 2, "now": 109.9})
    ops.append({"op": "sw_allow", "key": "a", "limit": 2, "now": 110.0})
    ops.append({"op": "sw_allow", "key": "b", "limit": 1, "now": 111.0})
    ops.append({"op": "sw_allow", "key": "c", "limit": 1, "now": 112.0})
    ops.append({"op": "sw_allow", "key": "d", "limit": 1, "now": 125.0})
    ops.append({"op": "sw_allow", "key": "zero", "limit": 0, "now": 126.0})

    # 4. seconds_to_midnight_utc
    for ts in [0.0, 43200.0, 86339.9, 86340.0, 86341.0, 86399.9, 1700000000.5]:
        ops.append({"op": "seconds_to_midnight", "now": ts})

    # 5. validate_settings & merge_settings
    for payload in [
        {},
        {"unknown_key": 123},
        {"enforce": "true"},
        {"enforce": True},
        {"enforce": False, "user_rpm": 0, "user_daily_tokens": 0, "global_daily_tokens": 0},
        {"user_rpm": True},
        {"user_rpm": -1},
        {"user_rpm": 10000},
        {"user_rpm": 10001},
        {"user_rpm": 10.5},
        {"user_daily_tokens": 50000000},
        {"user_daily_tokens": 50000001},
        {"global_daily_tokens": 5000000000},
        {"global_daily_tokens": 5000000001},
        {"enforce": True, "user_daily_token_typo": 10},
    ]:
        ops.append({"op": "validate_settings", "payload": payload})

    ops.append({"op": "merge_settings", "row": None})
    ops.append({"op": "merge_settings", "row": {"enforce": False, "user_rpm": 50, "user_daily_tokens": None}})

    # 6. finops_check: enforce off, exempt roles, whitespace non-exempt, empty user_id bypass, fail-open, precedence
    base_cfg = {"enforce": True, "user_daily_tokens": 1000, "user_rpm": 10, "global_daily_tokens": 5000}
    ops.append({"op": "finops_check", "settings": {"enforce": False, "user_rpm": 1}, "user_id": "u1", "role": "user", "rpm_allowed": False})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "Admin", "rpm_allowed": False, "budget_allowed": False, "global_used": 9999})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "owner", "rpm_allowed": False})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "SERVICE", "rpm_allowed": False})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": " admin ", "rpm_allowed": False})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "", "role": "user", "rpm_allowed": False, "budget_allowed": False, "global_used": 9999})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "user", "rpm_allowed": False, "budget_allowed": False, "global_used": 9999})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "user", "rpm_allowed": True, "budget_allowed": False, "global_used": 9999, "now": 86350.0})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "user", "rpm_allowed": True, "budget_allowed": True, "redis_available": True, "global_used": 5000, "now": 43200.0})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "user", "rpm_allowed": True, "budget_allowed": True, "redis_available": False, "global_used": 9999})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "user", "rpm_allowed": True, "budget_allowed": True, "redis_available": True, "global_used": 4999})
    ops.append({"op": "finops_check", "settings": base_cfg, "user_id": "u1", "role": "user", "rpm_allowed": False, "backend_error": True})

    OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

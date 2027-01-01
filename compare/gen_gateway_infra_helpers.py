#!/usr/bin/env python3
"""Generate JSONL parity corpus for M50 `gateway_infra_helpers`."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    reg_entries = [
        {"service_id": "core", "url_with_path": "https://core.supremeai.io/health/", "url_without_path": "https://core.supremeai.io///", "raises": False},
        {"service_id": "broken", "url_with_path": "", "url_without_path": "", "raises": True},
    ]

    ops: list[dict] = [
        # 1. redis_rate_limit (UB-177a)
        {"op": "rl_env_flag", "val": None, "default": "1"},
        {"op": "rl_env_flag", "val": "", "default": "1"},       # UB-177a: "" -> True!
        {"op": "rl_env_flag", "val": "  OFF ", "default": "1"},
        {"op": "rl_env_flag", "val": "false", "default": "1"},
        {"op": "rl_init_config", "window_s": 0, "max_requests": 10, "redis_url_arg": None, "redis_url_env": "", "prefix_arg": None, "prefix_env": "", "distributed_env": None},
        {"op": "rl_init_config", "window_s": 60, "max_requests": 10, "redis_url_arg": None, "redis_url_env": " rediss://upstash:6379 ", "prefix_arg": ":::", "prefix_env": "", "distributed_env": None},  # UB-177a: prefix=""
        {"op": "rl_init_config", "window_s": 60, "max_requests": 10, "redis_url_arg": "rediss://h", "redis_url_env": "", "prefix_arg": ":rl:v1:", "prefix_env": "", "distributed_env": "0"},
        {"op": "rl_reset"},
        {"op": "rl_check", "prefix": "rl", "window_s": 60, "max_requests": 2, "key": "ip:1.2.3.4", "now_ts": 120.2},
        {"op": "rl_check", "prefix": "rl", "window_s": 60, "max_requests": 2, "key": "ip:1.2.3.4", "now_ts": 125.7},
        {"op": "rl_check", "prefix": "rl", "window_s": 60, "max_requests": 2, "key": "ip:1.2.3.4", "now_ts": 179.9},
        {"op": "rl_check", "prefix": "rl", "window_s": 60, "max_requests": 2, "key": "ip:1.2.3.4", "now_ts": 180.0},

        # 2. registry_lookup (UB-177d)
        {"op": "registry_lookup", "entries": reg_entries, "available": True, "service_id": "core"},
        {"op": "registry_lookup", "entries": reg_entries, "available": True, "service_id": "broken"},
        {"op": "registry_lookup", "entries": reg_entries, "available": True, "service_id": "missing"},
        {"op": "registry_lookup", "entries": reg_entries, "available": False, "service_id": "core"},

        # 3. route_seam (`authed_json_object`)
        {"op": "authed_json_object", "authed": False, "raw_body": "{\"a\":1}", "invalid_json": "Bad JSON", "not_object": "Need dict"},
        {"op": "authed_json_object", "authed": True, "raw_body": "{broken", "invalid_json": "Bad JSON", "not_object": "Need dict"},
        {"op": "authed_json_object", "authed": True, "raw_body": "[1,2,3]", "invalid_json": "Bad JSON", "not_object": "Need dict"},
        {"op": "authed_json_object", "authed": True, "raw_body": "{\"ok\":true}", "invalid_json": "Bad JSON", "not_object": "Need dict"},

        # 4. sync_hub (UB-177b)
        {"op": "sync_normalize_platform", "raw": "  VSIX "},
        {"op": "sync_normalize_platform", "raw": "Desktop"},
        {"op": "sync_normalize_platform", "raw": "smartwatch"},
        {"op": "sync_supabase_env", "url": "https://demo.supabase.co/", "key": "svc"},
        {"op": "sync_supabase_env", "url": "https://evil.co/path?x=1", "key": "svc"},  # UB-177b: passes!
        {"op": "sync_supabase_env", "url": "http://demo.supabase.co", "key": "svc"},
        {"op": "sync_reset"},
        {"op": "sync_upsert", "user_key": None, "domain": "theme", "deviceId": "d1", "platform": "web", "updatedAt": 1000.0, "revision": 1, "payload": {"mode": "dark"}, "now_ms": 5000},
        {"op": "sync_upsert", "user_key": "u1", "domain": "unknown_dom", "deviceId": "d1", "platform": "web", "updatedAt": 1000.0, "revision": 1, "payload": {}, "now_ms": 5000},
        {"op": "sync_upsert", "user_key": "u1", "domain": "preferences", "deviceId": "d1", "platform": "ios", "updatedAt": 2000.9, "revision": 1, "payload": {"lang": "bn", "old_key": True}, "now_ms": 5000},
        # Older timestamp rejected (accepted=False, synced=True!)
        {"op": "sync_upsert", "user_key": "u1", "domain": "preferences", "deviceId": "d2", "platform": "android", "updatedAt": 1999.0, "revision": 2, "payload": {"lang": "en"}, "now_ms": 5000},
        # Equal timestamp accepted (`>=`) AND UB-177b preserves `old_key` in preferences!
        {"op": "sync_upsert", "user_key": "u1", "domain": "preferences", "deviceId": "d2", "platform": "android", "updatedAt": 2000.0, "revision": 3, "payload": {"lang": "en"}, "now_ms": 5000},
        # Legacy `workspace` domain + updatedAt<=0 falls back to now_ms
        {"op": "sync_upsert", "user_key": "u1", "domain": "workspace", "deviceId": "", "platform": "unknown", "updatedAt": 0.0, "revision": None, "payload": ["p1"], "now_ms": 1500},
        {"op": "sync_state", "user_key": "u1"},

        # 5. studio_data (`CustomerFields` & `change_platform`, UB-177c)
        {"op": "validate_customer", "payload": {"name": "  Ada Lovelace ", "email": " ada@example.com ", "tier": "Pro", "mrr": 49.5, "tokensUsed": 1200, "isDeveloperEligible": True}},
        # UB-177c: double-@ email passes ^\S+@\S+\.\S+$!
        {"op": "validate_customer", "payload": {"name": "Bob", "email": "a@b@c.com"}},
        {"op": "validate_customer", "payload": {"name": "Bob", "email": "bad@nodot"}},
        {"op": "validate_customer", "payload": {"name": "Bob", "email": "b@c.com", "role": "admin"}},  # extra='forbid'
        {"op": "validate_customer", "payload": {"name": "   ", "email": "b@c.com"}},
        {"op": "validate_customer", "payload": {"name": "Bob", "email": "b@c.com", "mrr": -1}},
        {"op": "change_platform", "mode": "settings", "patch": {"maintenanceMode": True, "defaultModelId": "m2", "announcementBanner": {"active": True, "level": "warning"}, "actor": "ops"}, "has_revision": True},
        {"op": "change_platform", "mode": "settings", "patch": {"actor": "ops"}, "has_revision": True},
        {"op": "change_platform", "mode": "settings", "patch": {"defaultModelId": "nonexistent"}, "has_revision": True},
        {"op": "change_platform", "mode": "settings", "patch": {"bogusField": 1}, "has_revision": True},
        {"op": "change_platform", "mode": "flag", "patch": {"name": "maintenance_mode", "enabled": True}, "has_revision": True},
        {"op": "change_platform", "mode": "flag", "patch": {"name": "beta_ui", "enabled": True}, "has_revision": False},
        {"op": "change_platform", "mode": "flag", "patch": {"name": "unknown_flag", "enabled": True}, "has_revision": True},
        # UB-177c: policy update ignores extra unknown keys!
        {"op": "change_platform", "mode": "policy", "patch": {"modelId": "m1", "minTier": "Enterprise", "extra_ignored": 42}, "has_revision": True},
        {"op": "change_platform", "mode": "policy", "patch": {"modelId": "m1"}, "has_revision": True},
    ]

    out_path = Path(__file__).resolve().parent / "corpus" / "gateway_infra_helpers.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for op in ops:
            fh.write(json.dumps(op, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {len(ops)} ops to {out_path}")


if __name__ == "__main__":
    main()

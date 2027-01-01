#!/usr/bin/env python3
"""Generate JSONL parity corpus for M47 `model_binding_store`."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    ops: list[dict] = [
        # 1. postgres_dsn & db_path
        {"op": "postgres_dsn", "path_env": "", "dsn_env": "", "supabase_url": "", "database_url": ""},
        {"op": "postgres_dsn", "path_env": "/tmp/local.db", "dsn_env": "postgres://a@b/c", "supabase_url": "", "database_url": ""},
        {"op": "postgres_dsn", "path_env": "", "dsn_env": "http://not-pg", "supabase_url": "postgresql://u:p@h/d", "database_url": "postgres://fallback/d"},
        {"op": "postgres_dsn", "path_env": "", "dsn_env": "", "supabase_url": "", "database_url": "  postgres://db/main  "},
        {"op": "db_path", "path_env": ""},
        {"op": "db_path", "path_env": "  /var/data/bindings.sqlite3  "},

        # 2. normalize_binding_key
        {"op": "normalize_binding_key", "scope": "provider", "label": "groq"},
        {"op": "normalize_binding_key", "scope": " KEY ", "label": " GEMINI_API_KEY_2 "},
        {"op": "normalize_binding_key", "scope": "web", "label": "chatgpt_web"},
        {"op": "normalize_binding_key", "scope": "invalid", "label": "groq"},
        {"op": "normalize_binding_key", "scope": "web", "label": "   "},

        # 3. validate_binding_payload (valid + errors + UB-174a/b!)
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["llama-3.3-70b", "qwen-32b"]}},
        {"op": "validate_binding_payload", "payload": {"scope": "key", "provider": "gemini", "label": "GEMINI_API_KEY_2", "models": ["gemini-2.5-flash", "gemini-2.5-pro"], "default_model": "gemini-2.5-pro", "vision_models": ["gemini-2.5-flash"], "rate_limit_per_min": 60, "priority": 10, "enabled": False, "note": "x" * 350}},
        {"op": "validate_binding_payload", "payload": {"scope": "key", "provider": "gemini", "models": ["m1"]}},
        {"op": "validate_binding_payload", "payload": {"provider": "bad/slug", "models": ["m1"]}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": []}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["   ", "\t"]}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1", "m1"]}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "default_model": "m2"}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "vision_models": ["v1", "v2", "v3", "v4"]}},
        # UB-174a: bool accepted as int for rate_limit_per_min=True & priority=False!
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "rate_limit_per_min": True, "priority": False}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "rate_limit_per_min": False}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "rate_limit_per_min": 0}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "priority": 1.5}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["m1"], "enabled": "yes"}},
        # UB-174b: non-string items in models coerced via str(m) + string vision_models iterated char-by-char
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": [123, None, True], "note": True}},
        {"op": "validate_binding_payload", "payload": {"provider": "groq", "models": ["a", "b"], "vision_models": "ab"}},
        {"op": "validate_binding_payload", "payload": {"scope": "web", "provider": "chatgpt_web", "models": ["gpt-5"]}},

        # 4. Full SQLite CRUD + audit + resolve + bound_models + UB-174c/d
        {"op": "reset_store"},
        {"op": "upsert_binding", "actor": "alice", "payload": {"scope": "provider", "provider": "groq", "models": ["qwen-32b", "llama-3.3-70b"], "default_model": "llama-3.3-70b", "priority": 50}},
        {"op": "upsert_binding", "actor": "bob", "payload": {"scope": "key", "provider": "groq", "label": "GROQ_API_KEY_2", "models": ["qwen-32b"], "priority": 10}},
        {"op": "upsert_binding", "actor": "bob", "payload": {"scope": "web", "provider": "chatgpt_web", "label": "chatgpt_web", "models": ["gpt-5", "gpt-4o"], "priority": 20}},
        # UB-174d: provider:gemini key with mismatched provider field "openai"!
        {"op": "upsert_binding", "actor": "carol", "payload": {"scope": "provider", "provider": "openai", "label": "gemini", "models": ["gpt-4o-mini"], "priority": 30}},
        {"op": "upsert_binding", "actor": "carol", "payload": {"scope": "provider", "provider": "mistral", "models": ["mistral-small"], "enabled": False, "priority": 5}},
        {"op": "list_bindings", "include_disabled": True},
        {"op": "list_bindings", "include_disabled": False},
        {"op": "get_binding", "binding_key": "key:GROQ_API_KEY_2"},
        {"op": "get_binding", "binding_key": "provider:missing"},

        # Resolution & bound_models
        {"op": "resolve_binding", "provider": "GROQ", "key_label": "GROQ_API_KEY_2"},
        {"op": "resolve_binding", "provider": "groq", "key_label": "GROQ_API_KEY_99"},
        {"op": "resolve_binding", "provider": "chatgpt_web", "key_label": ""},
        # UB-174d: resolves provider:gemini even though its provider field is "openai"!
        {"op": "resolve_binding", "provider": "gemini", "key_label": ""},
        {"op": "resolve_binding", "provider": "mistral", "key_label": ""},

        # bound_models: intersection preserves eligible order; empty eligible=[] hits UB-174c!
        {"op": "bound_models", "provider": "groq", "eligible": ["gemma-9b", "llama-3.3-70b", "qwen-32b"], "key_label": ""},
        {"op": "bound_models", "provider": "groq", "eligible": ["gemma-9b"], "key_label": ""},
        # UB-174c: empty eligible=[] returns bound models instead of []!
        {"op": "bound_models", "provider": "groq", "eligible": [], "key_label": ""},
        {"op": "bound_models", "provider": "chatgpt_web", "eligible": None, "key_label": ""},
        {"op": "bound_models", "provider": "unknown", "eligible": ["m1"], "key_label": ""},
        {"op": "bound_default_model", "provider": "groq", "key_label": ""},
        {"op": "bound_default_model", "provider": "groq", "key_label": "GROQ_API_KEY_2"},
        {"op": "bound_default_model", "provider": "mistral", "key_label": ""},

        # Delete existing + non-existent (UB-174d: non-existent delete still writes audit!) + recent_audit + status_snapshot
        {"op": "delete_binding", "binding_key": "provider:mistral", "actor": "ops"},
        {"op": "delete_binding", "binding_key": "provider:never_existed", "actor": "ops"},
        {"op": "recent_audit", "limit": 10},
        {"op": "status_snapshot", "path_env": "/tmp/custom.sqlite3", "dsn_env": "", "supabase_url": "", "database_url": "", "last_error": ""},
        {"op": "status_snapshot", "path_env": "", "dsn_env": "postgres://u@h/d", "supabase_url": "", "database_url": "", "last_error": "OperationalError"},
    ]

    out_path = Path(__file__).resolve().parent / "corpus" / "model_binding_store.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for op in ops:
            fh.write(json.dumps(op, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {len(ops)} ops to {out_path}")


if __name__ == "__main__":
    main()

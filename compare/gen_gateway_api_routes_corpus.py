#!/usr/bin/env python3
"""Generate deterministic parity corpus for M58 gateway_api_routes."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "gateway_api_routes.txt"

ops: list[dict] = []

# 1. _canonical_user_id
for c in [
    "usr-usr-0123456789ab",
    "usr-usr-0123456789AB",  # uppercase hex doesn't match _LOCAL_CLIENT_RE -> stays usr-usr-...
    "usr-550E8400-E29B-41D4-A716-446655440000",
    "usr-guest-9",
    "bob",
]:
    ops.append({"op": "canonical_uid", "client": c})

# 2. register validation
ops.append({"op": "register_validate", "email": "", "username": "  ALICE@Example.com ", "password": "secret!", "name": ""})
ops.append({"op": "register_validate", "email": "no-at", "password": "secret!", "name": ""})
ops.append({"op": "register_validate", "email": "a@b.com", "password": "12345", "name": "A"})

# 3. auth/me profile resolution
ops.append({"op": "auth_me", "client": "api-key", "quota": "standard"})
ops.append({"op": "auth_me", "client": "studio-admin", "quota": "standard", "admin_emails": ["z@x.com", "a@x.com"]})
ops.append({"op": "auth_me", "client": "alice", "quota": "unlimited", "admin_login_email": "ROOT@x.com"})
ops.append({"op": "auth_me", "client": "usr-usr-0123456789ab", "quota": "standard", "stored_email": "u@x.com", "stored_name": ""})
ops.append({"op": "auth_me", "client": "usr-usr-0123456789ab", "quota": "standard", "stored_email": "u@x.com", "stored_name": "Stored Name"})

# 4. logout_valid
ops.append({"op": "logout_valid", "has_claims": True, "has_exp": True, "client": "usr-123", "entropy": "e1"})
ops.append({"op": "logout_valid", "has_claims": True, "has_exp": True, "client": "api-key", "entropy": "e1"})
ops.append({"op": "logout_valid", "has_claims": True, "has_exp": False, "client": "admin", "entropy": "e1"})

# 5. config_layer L3 overrides
ops.append({"op": "l3_reset"})
ops.append({"op": "l3_set", "key": "   ", "value": 1})
ops.append({"op": "l3_set", "key": "unknown_key", "value": 1})
ops.append({"op": "l3_set", "key": "max_context_tokens", "value": [1, 2]})
ops.append({"op": "l3_set", "key": "max_context_tokens", "value": True})  # bool accepted!
ops.append({"op": "l3_delete", "key": "max_context_tokens"})
ops.append({"op": "l3_delete", "key": "max_context_tokens"})

# 6. conversation append_msg
ops.append({"op": "append_msg", "role": "", "content": None})
ops.append({"op": "append_msg", "role": "assistant", "content": "   "})
ops.append({"op": "append_msg", "role": "", "content": "hi"})

# 7. superadmin gates & binding put key & slot cooldown
ops.append({"op": "superadmin_gates", "superadmin_key": "s1", "x_superadmin_key": ""})  # API 403, UI 200!
ops.append({"op": "superadmin_gates", "superadmin_key": "s1", "x_superadmin_key": "wrong"})
ops.append({"op": "superadmin_gates", "superadmin_key": "s1", "x_superadmin_key": "s1"})
ops.append({"op": "binding_put_key", "path_key": "provider:gemini", "has_scope": False, "has_label": False})
ops.append({"op": "binding_put_key", "path_key": "provider:gemini", "has_scope": True, "scope": "slot", "has_label": False})
ops.append({"op": "slot_cooldown", "cooldown_until": 1005.9, "now": 1000.0})
ops.append({"op": "slot_cooldown", "cooldown_until": 990.0, "now": 1000.0})

# 8. virtual models & stream_alias & pm_consent & redact_telemetry & sse_pref_gate & agent_stream
ops.append({"op": "virtual_models", "healthy_total": 4})
ops.append({"op": "stream_alias", "body": [1, 2]})
ops.append({"op": "stream_alias", "body": {"message": "hello"}})
ops.append({"op": "stream_alias", "body": {"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}], "model": "supreme-core"}})
ops.append({"op": "pm_consent", "enabled": True, "policy_version": "personal-memory-v1"})
ops.append({"op": "pm_consent", "enabled": True, "policy_version": "old-v0"})
ops.append({"op": "pm_consent", "enabled": False, "policy_version": ""})
ops.append({"op": "redact_telemetry", "keys": ["total_keys", "providers", "keys", "key_details", "per_provider", "total_healthy_keys"]})
ops.append({"op": "sse_pref_gate", "authed": False, "caller_id": "u1", "path_user_id": "u1", "active_count": 0, "max_per_user": 3})
ops.append({"op": "sse_pref_gate", "authed": True, "caller_id": "anonymous", "path_user_id": "anonymous", "active_count": 0, "max_per_user": 3})
ops.append({"op": "sse_pref_gate", "authed": True, "caller_id": "u1", "path_user_id": "u2", "active_count": 0, "max_per_user": 3})
ops.append({"op": "sse_pref_gate", "authed": True, "caller_id": "u1", "path_user_id": "u1", "active_count": 3, "max_per_user": 3})
ops.append({"op": "sse_pref_gate", "authed": True, "caller_id": "u1", "path_user_id": "u1", "active_count": 2, "max_per_user": 3})
ops.append({"op": "agent_stream", "has_base": False})
ops.append({"op": "agent_stream", "has_base": True, "http_error_name": "ReadTimeout"})
ops.append({"op": "agent_stream", "has_base": True, "status_code": 503, "err_detail": "boom"})
ops.append({"op": "agent_stream", "has_base": True, "status_code": 403, "err_detail": "denied"})
ops.append({"op": "agent_stream", "has_base": True, "status_code": 200})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

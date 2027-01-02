#!/usr/bin/env python3
"""Generate deterministic parity corpus for M51 gateway_storage."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "gateway_storage.txt"

ops: list[dict] = []

# 1. Conversations & Messages (SQLite mode: ownership, title trim/120-char, empty title, auto-create, cascade delete, LIMIT)
ops.append({"op": "new", "mem_fallback": False})
ops.append({"op": "save_conv", "conv_id": "c1", "user_id": "", "title": "no owner", "now": 100})
ops.append({"op": "save_conv", "conv_id": "c1", "user_id": "u1", "title": "  " + "x" * 130 + "  ", "metadata": {"k": 1}, "now": 100})
ops.append({"op": "save_conv", "conv_id": "c1", "user_id": "u2", "title": "hijack", "now": 101})
ops.append({"op": "save_conv", "conv_id": "c1", "user_id": "u1", "title": None, "now": 102})
ops.append({"op": "save_conv", "conv_id": "c1", "user_id": "u1", "title": "", "now": 103})  # empty str -> "New Conversation"!
ops.append({"op": "add_msg", "conv_id": "c1", "role": "user", "content": "hello world", "msg_id": "m1", "extra": {"src": "web"}, "user_id": "u1", "now": 104})
ops.append({"op": "add_msg", "conv_id": "c1", "role": "assistant", "content": "hi back", "msg_id": "m2", "user_id": "u1", "now": 105})
ops.append({"op": "add_msg", "conv_id": "c1", "role": "user", "content": "nope", "msg_id": "m3", "user_id": "u2", "now": 106})
ops.append({"op": "add_msg", "conv_id": "c2", "role": "user", "content": "A" * 60, "msg_id": "m4", "user_id": "u1", "now": 107})
ops.append({"op": "add_msg", "conv_id": "c3", "role": "assistant", "content": "bot first", "msg_id": "m5", "user_id": "u2", "now": 108})
ops.append({"op": "get_conv", "conv_id": "c1", "user_id": "u1"})
ops.append({"op": "get_conv", "conv_id": "c1", "user_id": "u2"})
ops.append({"op": "get_conv", "conv_id": "c2", "user_id": "u1"})
ops.append({"op": "list_convs", "user_id": "u1", "limit": 50})
ops.append({"op": "list_convs", "user_id": "", "limit": 2})
ops.append({"op": "list_convs", "user_id": "", "limit": -1})
ops.append({"op": "del_conv", "conv_id": "c1", "user_id": "u2"})
ops.append({"op": "del_conv", "conv_id": "c1", "user_id": "u1"})
ops.append({"op": "get_conv", "conv_id": "c1", "user_id": ""})

# 2. Trusted Browsers (SQLite ON CONFLICT preserves revoked, <= now expiry, lazy delete, revoke counts)
ops.append({"op": "save_tb", "token_hash": "h" * 40, "email": "a@x.com", "expires_at": 1500, "user_agent": "UA1", "browser_id": "", "uid": "", "now": 1000})
ops.append({"op": "save_tb", "token_hash": "b" * 40, "email": "a@x.com", "expires_at": 2000, "user_agent": "UA2", "browser_id": "bid-2", "uid": "u-adm", "now": 1010})
ops.append({"op": "save_tb", "token_hash": "c" * 40, "email": "a@x.com", "expires_at": 2500, "user_agent": "UA3", "browser_id": "bid-3", "uid": "u-adm", "now": 1020})
ops.append({"op": "get_tb", "token_hash": "h" * 40, "now": 1499})
ops.append({"op": "get_tb", "token_hash": "h" * 40, "now": 1500})  # exact boundary -> expired & lazily deleted!
ops.append({"op": "del_tb", "token_hash": "h" * 40})  # already lazily deleted -> False!
ops.append({"op": "list_tb", "uid": "u-adm", "now": 1050})
ops.append({"op": "revoke_tb_hash", "token_hash": "b" * 40})
ops.append({"op": "revoke_tb_hash", "token_hash": "b" * 40})  # already revoked -> still True!
ops.append({"op": "save_tb", "token_hash": "b" * 40, "email": "new@x.com", "expires_at": 9000, "uid": "u-adm", "now": 1060})  # SQLite keeps revoked=1!
ops.append({"op": "get_tb", "token_hash": "b" * 40, "now": 1070})
ops.append({"op": "revoke_tb_all", "uid": "u-adm"})  # only bid-3 was unrevoked -> count=1!
ops.append({"op": "save_tb", "token_hash": "d" * 40, "email": "d@x.com", "expires_at": 1100, "browser_id": "bid-4", "uid": "u-adm", "now": 1080})
ops.append({"op": "purge_tb", "now": 1100})

# 3. User Preferences (defaults, hide_tool, unhide_tool, UB-170 combined patch overwrite)
ops.append({"op": "get_prefs", "user_id": "u1", "now": 1000})
ops.append({"op": "save_prefs", "user_id": "u1", "patch": {"action": "hide_tool", "tool_id": "search"}, "now": 1001})
ops.append({"op": "save_prefs", "user_id": "u1", "patch": {"action": "hide_tool", "tool_id": "calc", "theme": "solar"}, "now": 1002})
ops.append({"op": "save_prefs", "user_id": "u1", "patch": {"action": "unhide_tool", "tool_id": "search"}, "now": 1003})
ops.append({"op": "save_prefs", "user_id": "u1", "patch": {"hidden_tool_cards": ["x", "x"], "action": "hide_tool", "tool_id": "y"}, "now": 1004})  # UB-170!
ops.append({"op": "get_prefs", "user_id": "u1", "now": 1005})

# 4. User Passkeys (SQLite mode)
ops.append({"op": "save_pk", "credential_id": "cred-1", "user_id": "u1", "role": "admin", "device_name": "Mac", "counter": 1, "now": 1000})
ops.append({"op": "save_pk", "credential_id": "cred-2", "user_id": "u1", "role": "user", "device_name": "Phone", "counter": 0, "now": 1005})
ops.append({"op": "upd_pk", "credential_id": "cred-1", "counter": 5, "now": 1010})
ops.append({"op": "get_pk", "credential_id": "cred-1"})
ops.append({"op": "list_pk", "user_id": "u1"})
ops.append({"op": "revoke_pk", "credential_id": "cred-1", "user_id": "u2"})
ops.append({"op": "revoke_pk", "credential_id": "cred-1", "user_id": "u1"})
ops.append({"op": "get_pk", "credential_id": "cred-1"})
ops.append({"op": "save_pk", "credential_id": "cred-1", "user_id": "u1", "role": "admin", "device_name": "Mac2", "counter": 9, "now": 1020})  # SQLite preserves revoked!
ops.append({"op": "get_pk", "credential_id": "cred-1"})

# 5. Users & Guest Tokens (SQLite mode — reproduces P0 AttributeError on verify_guest!)
ops.append({"op": "create_user", "email": "bad-email", "password": "secret1", "user_id": "usr-000000000001", "now": 1000})
ops.append({"op": "create_user", "email": "alice@example.com", "password": "123", "user_id": "usr-000000000001", "now": 1000})
ops.append({"op": "create_user", "email": "  ALICE@Example.COM ", "password": "secret1", "name": "", "user_id": "usr-000000000001", "now": 1000})
ops.append({"op": "create_user", "email": "alice@example.com", "password": "secret2", "user_id": "usr-000000000002", "now": 1001})
ops.append({"op": "get_user_id", "user_id": "usr-000000000001"})
ops.append({"op": "get_user_email", "email": "ALICE@example.com"})
ops.append({"op": "verify_guest", "token": "missing-tok", "now": 1000})
ops.append({"op": "save_guest", "user_id": "g1", "token": "guest-tok-1", "ttl": 300, "now": 1000})
ops.append({"op": "verify_guest", "token": "guest-tok-1", "now": 1050})  # P0 AttributeError!

# 6. Private User Stores (atomic batch rollback on owner collision, allowlist, CRUD) & App Settings
ops.append({"op": "save_store_batch", "table": "bad_table", "user_id": "u1", "records": [{"id": "r1", "data": {}}], "now": 1000})
ops.append({"op": "save_store_batch", "table": "user_projects", "user_id": "u1", "records": [{"id": "p1", "data": {"name": "Alpha"}}, {"id": "p2", "data": {"name": "Beta"}}], "now": 1000})
ops.append({"op": "save_store_batch", "table": "user_projects", "user_id": "u2", "records": [{"id": "p3", "data": {"name": "Gamma"}}, {"id": "p1", "data": {"name": "Hijack"}}], "now": 1010})  # Atomic rollback!
ops.append({"op": "list_store", "table": "user_projects", "user_id": "u2"})  # p3 must NOT exist!
ops.append({"op": "get_store", "table": "user_projects", "user_id": "u1", "record_id": "p1"})
ops.append({"op": "del_store", "table": "user_projects", "user_id": "u1", "record_id": "p1"})
ops.append({"op": "del_store", "table": "user_projects", "user_id": "u1", "record_id": "p1"})
ops.append({"op": "get_setting", "key": "safety_mode", "default": False})
ops.append({"op": "set_setting", "key": "safety_mode", "value": {"enabled": True, "level": 2}, "now": 1000})
ops.append({"op": "get_setting", "key": "safety_mode", "default": False})

# 7. Memory-fallback mode differences (trusted browser un-revoke on overwrite, get_user_by_email leaks password_hash, verify_guest works with < now, user stores unavailable)
ops.append({"op": "new", "mem_fallback": True})
ops.append({"op": "save_conv", "conv_id": "c1", "user_id": "u1", "title": "x", "now": 1000})
ops.append({"op": "save_tb", "token_hash": "f" * 40, "email": "f@x.com", "expires_at": 2000, "uid": "u1", "now": 1000})
ops.append({"op": "revoke_tb_hash", "token_hash": "f" * 40})
ops.append({"op": "save_tb", "token_hash": "f" * 40, "email": "f2@x.com", "expires_at": 3000, "uid": "u1", "now": 1010})  # fallback resets revoked=False!
ops.append({"op": "get_tb", "token_hash": "f" * 40, "now": 1020})
ops.append({"op": "create_user", "email": "bob@example.com", "password": "secret1", "user_id": "usr-000000000009", "now": 1000})
ops.append({"op": "get_user_email", "email": "bob@example.com"})  # leaks password_hash in fallback!
ops.append({"op": "get_user_id", "user_id": "usr-000000000009"})  # strips password_hash!
ops.append({"op": "save_guest", "user_id": "g9", "token": "gt-9", "ttl": 300, "now": 1000})
ops.append({"op": "verify_guest", "token": "gt-9", "now": 1300})  # exact boundary: 1300 < 1300 False -> VALID!
ops.append({"op": "verify_guest", "token": "gt-9", "now": 1301})  # 1300 < 1301 True -> None!
ops.append({"op": "list_store", "table": "user_projects", "user_id": "u1"})
ops.append({"op": "set_setting", "key": "k1", "value": [1, 2, 3], "now": 1000})
ops.append({"op": "get_setting", "key": "k1", "default": None})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

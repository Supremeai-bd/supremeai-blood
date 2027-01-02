#!/usr/bin/env python3
"""Generate deterministic parity corpus for M55 compat_workspace_and_hitl."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "compat_workspace_and_hitl.txt"

ops: list[dict] = []

# 1. mask_secret (short, exact 12, long, unicode)
for raw in ["", "12345678901", "123456789012", "sk-supreme-abcdef123456", "বাংলা১২৩৪৫৬৭৮৯০"]:
    ops.append({"op": "mask_secret", "raw": raw})

# 2. validate_api_key
for body, existing in [
    ({"name": "  My Key  ", "rateLimitRpm": 60, "scopes": ["chat:write", "models:read", "chat:write"]}, {}),
    ({"name": "   "}, {}),
    ({"name": "x" * 101}, {}),
    ({"name": "ok", "rateLimitRpm": "abc"}, {}),
    ({"name": "ok", "rateLimitRpm": True}, {}),
    ({"name": "ok", "rateLimitRpm": 0}, {}),
    ({"name": "ok", "rateLimitRpm": 60001}, {}),
    ({"name": "ok", "scopes": ["chat:write", "evil:scope"]}, {}),
    ({"name": "ok", "permissions": ["agents:invoke"]}, {}),
    ({}, {"name": "Inherited", "rateLimitRpm": 300, "scopes": ["knowledge:read"]}),
]:
    ops.append({"op": "validate_api_key", "body": body, "existing": existing})

# 3. api_key_status
valid_rec = {
    "id": "k_" + "a" * 32,
    "provider": "supremeai",
    "token_hash": "b" * 64,
    "expires_at": 2000.0,
    "scopes": ["chat:write"],
    "rateLimitRpm": 120,
    "status": "active",
    "healthStatus": "healthy",
}
ops.append({"op": "api_key_status", "record": valid_rec, "now": 1999.0})
ops.append({"op": "api_key_status", "record": valid_rec, "now": 2000.0})  # <= now expired!
ops.append({"op": "api_key_status", "record": {**valid_rec, "status": "revoked"}, "now": 1000.0})
ops.append({"op": "api_key_status", "record": {**valid_rec, "provider": "openai"}, "now": 1000.0})
ops.append({"op": "api_key_status", "record": {**valid_rec, "secret_ciphertext": "enc"}, "now": 1000.0})
ops.append({"op": "api_key_status", "record": {**valid_rec, "status": "weird"}, "now": 1000.0})

# 4. browser_origin
for raw in [
    "",
    "https://browser.example.com/v1///",
    "http://browser.example.com:8443/api/",
    "http://localhost:9222/",
    "http://127.0.0.1:9222/x",
    "http://[::1]:9222/",
    "ftp://browser.example.com",
    "https://user:pass@browser.example.com",
    "https://browser.example.com?a=1",
    "https://browser.example.com#frag",
]:
    ops.append({"op": "browser_origin", "raw": raw})

# 5. browser_proof
ops.append({"op": "browser_proof", "owner": "bad owner!", "browser_token": "sec", "now": 1700000000})
ops.append({"op": "browser_proof", "owner": "usr-abc.1:2", "browser_token": "   ", "now": 1700000000})
ops.append({"op": "browser_proof", "owner": "usr-abc.1:2", "browser_token": "tok1", "stealth_secret": "s2", "now": 1700000000})
ops.append({"op": "browser_proof", "owner": "usr-abc.1:2", "master_key": "m3", "signing_secret": "k4", "now": 1700000000})

# 6. HITL stateful lifecycle
ops.append({"op": "hitl_reset"})
ops.append({"op": "hitl_register", "id": "h1", "action_name": "deploy", "context": {"run_id": 123}})
ops.append({"op": "hitl_register", "id": "h1", "action_name": "deploy"})  # 409 dup
ops.append({"op": "hitl_register", "id": "h2", "action_name": "pr", "context": {"pr_number": "99"}})
ops.append({"op": "hitl_register", "id": "h3", "action_name": "both", "context": {"run_id": 1, "pr_number": 2}})
ops.append({"op": "hitl_register", "id": "h4", "action_name": "badid", "context": {"run_id": True}})
ops.append({"op": "hitl_register", "id": "h5", "action_name": "local", "context": {}})
ops.append({"op": "hitl_pending"})
ops.append({"op": "hitl_resolve", "id": "h1", "decision": "maybe"})  # 400
ops.append({"op": "hitl_resolve", "id": "missing", "decision": "approved"})  # 404
ops.append({"op": "hitl_resolve", "id": "h3", "decision": "approved"})  # 422 both targets
ops.append({"op": "hitl_resolve", "id": "h4", "decision": "approved"})  # 422 bool target
ops.append({"op": "hitl_resolve", "id": "h1", "decision": "approved", "gh_get_status": 500, "gh_get_payload": []})  # 502 GET fail stays pending
ops.append({"op": "hitl_resolve", "id": "h1", "decision": "approved", "gh_get_status": 200, "gh_get_payload": [{"environment": {"id": True}}]})  # 502 bool env id
ops.append({"op": "hitl_resolve", "id": "h1", "decision": "approved", "gh_get_status": 200, "gh_get_payload": []})  # 409 empty env list
ops.append({"op": "hitl_resolve", "id": "h1", "decision": "approved", "gh_get_status": 200, "gh_get_payload": [{"environment": {"id": 7}}], "gh_post_status": 200})  # ok!
ops.append({"op": "hitl_resolve", "id": "h1", "decision": "approved"})  # 409 already resolved
ops.append({"op": "hitl_resolve", "id": "h2", "decision": "rejected", "reason": "unsafe", "gh_post_status": 500})  # 502 -> indeterminate
ops.append({"op": "hitl_resolve", "id": "h2", "decision": "rejected"})  # 409 indeterminate
ops.append({"op": "hitl_resolve", "id": "h5", "decision": "approved"})  # ok local
ops.append({"op": "hitl_pending"})

# 7. SSE one-time tickets (< now boundary)
ops.append({"op": "hitl_issue_ticket", "ticket": "t1", "now": 1000.0})
ops.append({"op": "hitl_issue_ticket", "ticket": "t2", "now": 1060.0})  # t1 exp=1060 not < 1060!
ops.append({"op": "hitl_consume_ticket", "ticket": "t1", "now": 1060.0})  # valid at exact exp!
ops.append({"op": "hitl_consume_ticket", "ticket": "t1", "now": 1060.0})  # one-time -> false
ops.append({"op": "hitl_consume_ticket", "ticket": "t2", "now": 1120.1})  # expired -> false

# 8. mcp_gateway slug claim (case-sensitive Bearer quirk!)
ops.append({"op": "mcp_claim", "auth_header": "Bearer secret-tok", "slug": "  MyStudio  "})
ops.append({"op": "mcp_claim", "auth_header": "bearer secret-tok", "slug": "mystudio"})  # lowercase bearer -> default_user!
ops.append({"op": "mcp_claim", "auth_header": "", "slug": "   "})  # 400 empty

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

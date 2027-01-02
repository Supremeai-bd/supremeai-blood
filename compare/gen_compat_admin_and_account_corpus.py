#!/usr/bin/env python3
"""Generate deterministic parity corpus for M56 compat_admin_and_account."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "compat_admin_and_account.txt"

SECRET = "JBSWY3DPEHPK3PXP"
NOW_S = 1700000000


def _totp_code(secret: str, ts: int) -> str:
    key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))
    msg = struct.pack(">Q", ts // 30)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


VALID_OTP = _totp_code(SECRET, NOW_S)

ops: list[dict] = []

# 1. fe_verify_2fa (downgrade guard, 503 missing secret, 401 bad otp, 200 valid + trustFor7Days)
ops.append({"op": "verify_2fa", "body": [1, 2], "sup_secret": SECRET, "now_s": NOW_S})
ops.append({"op": "verify_2fa", "body": {"method": "biometric", "token": VALID_OTP}, "sup_secret": SECRET, "now_s": NOW_S})
ops.append({"op": "verify_2fa", "body": {"method": "TOTP", "token": VALID_OTP}, "sup_secret": SECRET, "now_s": NOW_S})  # case-sensitive!
ops.append({"op": "verify_2fa", "body": {"method": "totp", "token": VALID_OTP}, "sup_secret": "", "admin_secret": "", "now_s": NOW_S})
ops.append({"op": "verify_2fa", "body": {"token": "000000"}, "sup_secret": SECRET, "now_s": NOW_S})
ops.append({"op": "verify_2fa", "body": {"otp": VALID_OTP}, "sup_secret": "", "admin_secret": SECRET, "now_s": NOW_S})
ops.append({"op": "verify_2fa", "body": {"token": f"  {VALID_OTP}  ", "trustFor7Days": True}, "sup_secret": SECRET, "now_s": NOW_S})

# 2. fe_admin_auth_verify
ops.append({"op": "admin_auth_verify", "passkey": "abc", "admin_passkey": "", "admin_login_password": "", "mcp_admin_key": ""})
ops.append({"op": "admin_auth_verify", "passkey": "   ", "admin_passkey": "p1"})
ops.append({"op": "admin_auth_verify", "passkey": "wrong", "admin_passkey": "p1", "mcp_admin_key": "m3"})
ops.append({"op": "admin_auth_verify", "passkey": "  m3  ", "admin_passkey": "p1", "mcp_admin_key": "  m3  "})

# 3. control_plane safety modes & commit provenance
for s in ["read-only", "dry-run-hitl", "operator-override", "unknown", ""]:
    ops.append({"op": "get_safety_mode", "stored": s})
for s in ["read-only", "operator-override", "unsafe"]:
    ops.append({"op": "set_safety_mode", "mode": s})
for sha in ["", "9d5065c1234567", "abc"]:
    ops.append({"op": "overview_commit", "git_sha": sha})

# 4. tower_approval_config & normalize_tower_approvals
ops.append({"op": "tower_config", "render_mcp": " https://tower.example/// ", "mcp_tower": "https://b", "mcp_admin_key": " k1 ", "mcp_api_key": "k2"})
ops.append({"op": "tower_config", "render_mcp": "", "mcp_tower": "https://b/", "mcp_admin_key": "", "mcp_api_key": "k2"})
ops.append({"op": "normalize_tower", "raw": {"pending": [
    {"id": "REQ-1", "tool": "deploy", "summary": "push prod", "actor": "bot", "status": "PENDING", "risk": "CRITICAL", "target": "/prod"},
    {"requestId": "  REQ-2 ", "action": "restart", "description": "svc"},
    {"id": "   "},
    "not-a-dict",
]}})
ops.append({"op": "normalize_tower", "raw": [{"requestId": "REQ-9", "reason": "direct list"}]})

# 5. cp_hitl_resolve routing
ops.append({"op": "cp_hitl_route", "hid": "REQ-1", "body": {"decision": "maybe"}, "local_exists": False})
ops.append({"op": "cp_hitl_route", "hid": "REQ-1", "body": {"decision": "approved"}, "local_exists": False})
ops.append({"op": "cp_hitl_route", "hid": "REQ-1", "body": {"decision": "approved"}, "local_exists": True})
ops.append({"op": "cp_hitl_route", "hid": "h1", "body": {"decision": "rejected"}, "local_exists": True})

# 6. chat_title & github defaults
ops.append({"op": "chat_title", "messages": []})
ops.append({"op": "chat_title", "messages": [{"role": "user", "content": ""}]})
ops.append({"op": "chat_title", "messages": [{"role": "user", "content": "A" * 60}]})
ops.append({"op": "gh_defaults", "body": {}})
ops.append({"op": "gh_defaults", "body": {"ref": "release", "body": "LGTM", "merge_method": "rebase"}})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

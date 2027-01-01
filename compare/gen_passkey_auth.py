#!/usr/bin/env python3
"""Generate JSONL parity corpus for M48 `passkey_auth` & `passkey_store`."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import struct
from pathlib import Path


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _make_auth_data(rp_id: str, flags: int, sign_count: int) -> str:
    return (hashlib.sha256(rp_id.encode("utf-8")).digest() + struct.pack(">BI", flags, sign_count)).hex()


def _make_keygen_token(client: str, quota: str, entropy: str, exp: int, secret: str) -> str:
    payload = f"{client}.{quota}.{entropy}.{exp}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"sk-supreme-{payload}-{sig}"


def main() -> None:
    secret = "test-passkey-master-secret-48"
    now_s = 1700000000
    tok_admin = _make_keygen_token("studio-admin", "unlimited", "a1b2c3d4e5f60718", now_s + 3600, secret)
    tok_uuid = _make_keygen_token("usr-12345678-1234-1234-1234-123456789abc", "standard", "a1b2c3d4e5f60718", now_s + 3600, secret)
    tok_legacy = _make_keygen_token("usr-abcdef01-2345-67", "standard", "a1b2c3d4e5f60718", now_s + 3600, secret)
    tok_guest = _make_keygen_token("guest", "free", "a1b2c3d4e5f60718", now_s + 3600, secret)

    cd_reg_ok = _b64u(json.dumps({"type": "webauthn.create", "challenge": "ch-reg-1", "origin": "https://studio.supremeai.io"}).encode())
    cd_reg_bad_origin = _b64u(json.dumps({"type": "webauthn.create", "challenge": "ch-reg-2", "origin": "https://evil.io"}).encode())
    cd_wrong_type = _b64u(json.dumps({"type": "webauthn.get", "challenge": "ch-reg-3", "origin": "https://studio.supremeai.io"}).encode())
    cd_nonbrowser_http = _b64u(json.dumps({"type": "webauthn.get", "challenge": "ch-log-1", "origin": "http://sub.supremeai.io"}).encode())
    cd_expired = _b64u(json.dumps({"type": "webauthn.get", "challenge": "ch-exp-1", "origin": "https://studio.supremeai.io"}).encode())

    ops: list[dict] = [
        # 1. b64url_encode & b64url_decode (incl UB-175a)
        {"op": "b64url_encode", "hex": ""},
        {"op": "b64url_encode", "hex": "fbfffe"},
        {"op": "b64url_encode", "hex": "41424344"},
        {"op": "b64url_decode", "s": "-__-"},
        {"op": "b64url_decode", "s": "QUJD!@#"},  # UB-175a: ignores non-b64 bytes
        {"op": "b64url_decode", "s": "A"},        # invalid len % 4 == 1

        # 2. relying_party (incl UB-175b)
        {"op": "relying_party", "origin": "https://Studio.SupremeAI.io:443", "host": "ignored:8000", "has_host": True},
        {"op": "relying_party", "origin": "http://127.0.0.1:3000", "host": "127.0.0.1:3000", "has_host": True},
        {"op": "relying_party", "origin": "", "host": "api.supremeai.io:8080", "has_host": True},
        {"op": "relying_party", "origin": "", "host": "[::1]:8000", "has_host": True},  # UB-175b -> "["
        {"op": "relying_party", "origin": "", "host": "", "has_host": False},

        # 3. Challenge lifecycle (incl UB-175c)
        {"op": "reset_challenges"},
        {"op": "issue_challenge", "user_id": "usr-admin-primary", "ceremony": "register", "origin": "https://studio.supremeai.io", "host": "", "has_host": True, "challenge_b64": "ch-reg-1", "now_ts": 1000.0},
        {"op": "consume_challenge", "client_data_b64": cd_reg_ok, "ceremony": "register", "now_ts": 1100.0},
        # Replay of single-use challenge must fail
        {"op": "consume_challenge", "client_data_b64": cd_reg_ok, "ceremony": "register", "now_ts": 1101.0},
        {"op": "issue_challenge", "user_id": "usr-admin-primary", "ceremony": "register", "origin": "https://studio.supremeai.io", "host": "", "has_host": True, "challenge_b64": "ch-reg-2", "now_ts": 1000.0},
        {"op": "consume_challenge", "client_data_b64": cd_reg_bad_origin, "ceremony": "register", "now_ts": 1010.0},
        {"op": "issue_challenge", "user_id": "usr-admin-primary", "ceremony": "register", "origin": "https://studio.supremeai.io", "host": "", "has_host": True, "challenge_b64": "ch-reg-3", "now_ts": 1000.0},
        {"op": "consume_challenge", "client_data_b64": cd_wrong_type, "ceremony": "register", "now_ts": 1010.0},
        # Non-browser caller (origin==""): UB-175c accepts http:// subdomain!
        {"op": "issue_challenge", "user_id": "", "ceremony": "login", "origin": "", "host": "supremeai.io:443", "has_host": True, "challenge_b64": "ch-log-1", "now_ts": 1000.0},
        {"op": "consume_challenge", "client_data_b64": cd_nonbrowser_http, "ceremony": "login", "now_ts": 1300.0},  # exact boundary expires_at == now_ts is still valid!
        # Expired challenge (now_ts > expires_at)
        {"op": "issue_challenge", "user_id": "", "ceremony": "login", "origin": "https://studio.supremeai.io", "host": "", "has_host": True, "challenge_b64": "ch-exp-1", "now_ts": 1000.0},
        {"op": "consume_challenge", "client_data_b64": cd_expired, "ceremony": "login", "now_ts": 1300.1},
        {"op": "consume_challenge", "client_data_b64": "A", "ceremony": "login", "now_ts": 1000.0},

        # 4. check_authenticator_data & check_sign_counter (incl UB-175d)
        {"op": "check_authenticator_data", "auth_hex": _make_auth_data("studio.supremeai.io", 0x05, 7), "rp_id": "studio.supremeai.io"},
        {"op": "check_authenticator_data", "auth_hex": _make_auth_data("other.io", 0x05, 7), "rp_id": "studio.supremeai.io"},
        {"op": "check_authenticator_data", "auth_hex": _make_auth_data("studio.supremeai.io", 0x01, 7), "rp_id": "studio.supremeai.io"},  # UP without UV
        {"op": "check_authenticator_data", "auth_hex": "deadbeef", "rp_id": "studio.supremeai.io"},
        {"op": "check_sign_counter", "stored_counter": 5, "auth_sign_count": 6},
        {"op": "check_sign_counter", "stored_counter": 5, "auth_sign_count": 5},
        {"op": "check_sign_counter", "stored_counter": 5, "auth_sign_count": 0},  # UB-175d: 0 allowed!

        # 5. owner_from_keygen_token & mint_session_params
        {"op": "owner_from_keygen_token", "token": tok_admin, "secret": secret, "now_s": now_s, "env_mode": "test", "active_session": True},
        {"op": "owner_from_keygen_token", "token": tok_uuid, "secret": secret, "now_s": now_s, "env_mode": "test", "active_session": True},
        {"op": "owner_from_keygen_token", "token": tok_legacy, "secret": secret, "now_s": now_s, "env_mode": "test", "active_session": True},
        {"op": "owner_from_keygen_token", "token": tok_guest, "secret": secret, "now_s": now_s, "env_mode": "test", "active_session": True},
        {"op": "mint_session_params", "owner": "usr-admin-primary"},
        {"op": "mint_session_params", "owner": "usr-abcdef01-2345-67"},
        {"op": "mint_session_params", "owner": "12345678-1234-1234-1234-123456789abc"},
        {"op": "mint_session_params", "owner": "usr-guest-1234"},

        # 6. passkey_store durable_config + CRUD/conflict/revoke
        {"op": "durable_config", "url": "https://abc.supabase.co/", "key": "svc-key"},
        {"op": "durable_config", "url": "http://abc.supabase.co", "key": "svc-key"},
        {"op": "durable_config", "url": "https://abc.supabase.co/extra", "key": "svc-key"},
        {"op": "durable_config", "url": "https://user:pass@abc.supabase.co", "key": "svc-key"},
        {"op": "durable_config", "url": "https://:pass@abc.supabase.co", "key": "svc-key"},  # UB-175d!
        {"op": "reset_pk_store"},
        {"op": "pk_save", "credential_id": "cred-1", "user_id": "u1", "role": "user", "public_key_spki": "spki-1", "device_name": "MacBook", "counter": 1, "now_ts": 100.0},
        {"op": "pk_save", "credential_id": "cred-2", "user_id": "u1", "role": "user", "public_key_spki": "spki-2", "device_name": "iPhone", "counter": 0, "now_ts": 200.0},
        {"op": "pk_save", "credential_id": "cred-1", "user_id": "u2", "role": "user", "public_key_spki": "spki-x", "device_name": "Evil", "counter": 0, "now_ts": 250.0},
        {"op": "pk_update_usage", "credential_id": "cred-1", "new_counter": 5, "now_ts": 300.0},
        {"op": "pk_get", "credential_id": "cred-1"},
        {"op": "pk_list", "user_id": "u1"},
        {"op": "pk_revoke", "credential_id": "cred-1", "user_id": "u2"},
        {"op": "pk_revoke", "credential_id": "cred-1", "user_id": "u1"},
        {"op": "pk_get", "credential_id": "cred-1"},
        {"op": "pk_save", "credential_id": "cred-1", "user_id": "u1", "role": "user", "public_key_spki": "spki-1", "device_name": "Resurrect", "counter": 0, "now_ts": 400.0},
        {"op": "pk_list", "user_id": "u1"},
    ]

    out_path = Path(__file__).resolve().parent / "corpus" / "passkey_auth.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for op in ops:
            fh.write(json.dumps(op, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {len(ops)} ops to {out_path}")


if __name__ == "__main__":
    main()

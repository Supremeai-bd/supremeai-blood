#!/usr/bin/env python3
"""Deterministic corpus generator for M28 `auth_identity` parity."""
from __future__ import annotations

import hashlib
import hmac
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "auth_identity.txt"

SEC = "supremeai-identity-secret-7777"
ENT = "0123456789abcdef0123456789abcdef"


def sign(payload: str) -> str:
    sig = hmac.new(SEC.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"sk-supreme-{payload}-{sig}"


def main() -> None:
    rows: list[dict] = []
    env_ok = {"SUPREMEAI_MASTER_KEY": SEC}
    srv_ok = {"active_session": True, "has_api_key_auth": True, "api_key_type": "unified"}

    # 1. is_registered_user_id (UB-121c lowercase-only UUID)
    for uid in [
        "usr-admin-primary",
        "usr-abcdef012345",
        "usr-ABCDEF012345",
        "usr-abcdef01234",
        "usr-abcdef0123456",
        "550e8400-e29b-41d4-a716-446655440000",
        "550E8400-E29B-41D4-A716-446655440000",
        "usr-guest-deadbeef",
        "usr-client-deadbeef",
        "",
    ]:
        rows.append({"op": "is_registered", "user_id": uid})

    # 2. extract_token (Bearer precedence, case-insensitive Bearer, UB-121b empty Bearer no fallback)
    for auth_h, key_h in [
        ("Bearer tok-1", "key-1"),
        ("  BEARER   tok-2  ", "key-2"),
        ("Bearer   ", "key-3"),
        ("Basic dXNlcjpwYXNz", "  key-4  "),
        ("", "key-5"),
        ("", ""),
    ]:
        rows.append({"op": "extract_token", "authorization": auth_h, "x_supremeai_key": key_h})

    # Build signed tokens for every principal branch
    t_guest_ok = sign(f"guest.guest.{ENT}.1700000600")
    t_guest_noexp = sign(f"guest.guest.{ENT}")
    t_guest_badq = sign(f"guest.pro.{ENT}.1700000600")
    t_guest_badent = sign("guest.guest.short.1700000600")
    t_admin_shortent = sign("admin.unlimited.short")  # UB-121c: bypasses entropy check!
    t_studio_admin = sign(f"studio-admin.unlimited.{ENT}.1700000600")
    t_usr_admin = sign(f"usr-admin-primary.unlimited.{ENT}.1700000600")
    t_apikey = sign(f"api-key.tier1.{ENT}.1700000600")
    t_usr_usr = sign(f"usr-usr-abcdef012345.pro.{ENT}.1700000600")
    t_usr_uuid_upper = sign(f"usr-550E8400-E29B-41D4-A716-446655440000.pro.{ENT}.1700000600")
    t_svc_ok = sign(f"worker-bot.tier1.{ENT}.1700000600")
    t_svc_badent = sign("worker-bot.tier1.NOTHEX32.1700000600")
    t_usr_anon = sign(f"usr-anonymous.tier1.{ENT}.1700000600")
    t_usr_guest_lit = sign(f"usr-guest.tier1.{ENT}.1700000600")

    # 3. verified_guest_claims
    for tok in [t_guest_ok, t_guest_noexp, t_guest_badq, t_guest_badent, t_svc_ok, "bad"]:
        rows.append({"op": "verified_guest", "token": tok, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})

    # 4. resolve_user_id_from_token (both require_registered=False and True)
    for tok in [
        t_guest_ok,
        t_guest_noexp,
        t_admin_shortent,
        t_studio_admin,
        t_usr_admin,
        t_apikey,
        t_usr_usr,
        t_usr_uuid_upper,
        t_svc_ok,
        t_svc_badent,
        t_usr_anon,
        t_usr_guest_lit,
        "invalid-token",
    ]:
        rows.append({"op": "resolve_token", "token": tok, "require_registered": False, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})
        rows.append({"op": "resolve_token", "token": tok, "require_registered": True, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})

    # 5. resolve_user_id (request headers + guest cookie fallback + cookie rejection for non-guest)
    rows.append({"op": "resolve_request", "authorization": f"Bearer {t_usr_uuid_upper}", "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})
    rows.append({"op": "resolve_request", "x_supremeai_key": t_svc_ok, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})
    rows.append({"op": "resolve_request", "guest_cookie": t_guest_ok, "require_registered": False, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})
    rows.append({"op": "resolve_request", "guest_cookie": t_guest_ok, "require_registered": True, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})
    # Non-guest token in guest cookie is rejected by verified_guest_claims check!
    rows.append({"op": "resolve_request", "guest_cookie": t_studio_admin, "require_registered": False, "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})
    rows.append({"op": "resolve_request", "authorization": "Bearer   ", "x_supremeai_key": t_studio_admin, "guest_cookie": "", "env": env_ok, "now_s": 1700000100, "server_state": srv_ok})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

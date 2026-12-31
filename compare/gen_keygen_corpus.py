#!/usr/bin/env python3
"""Deterministic corpus generator for M27 `keygen` parity."""
from __future__ import annotations

import hashlib
import hmac
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "keygen.txt"

SEC = "supremeai-test-master-secret-9999"
ENT = "0123456789abcdef0123456789abcdef"


def sign(secret: str, payload: str) -> str:
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"sk-supreme-{payload}-{sig}"


def main() -> None:
    rows: list[dict] = []
    env_ok = {"SUPREMEAI_MASTER_KEY": SEC}

    # 1. get_signing_secret precedence & UB-120(a) whitespace shadow
    rows.append({"op": "secret", "env": {}})
    rows.append({"op": "secret", "env": {"JWT_SECRET": "jwt-sec"}})
    rows.append({"op": "secret", "env": {"API_KEY_SIGNING_SECRET": "api-sec", "JWT_SECRET": "jwt-sec"}})
    rows.append({"op": "secret", "env": {"SUPREMEAI_MASTER_KEY": "master", "API_KEY_SIGNING_SECRET": "api-sec"}})
    # UB-120(a): whitespace shadows API_KEY_SIGNING_SECRET
    rows.append({"op": "secret", "env": {"SUPREMEAI_MASTER_KEY": "   ", "API_KEY_SIGNING_SECRET": "api-sec"}})

    # 2. generate_key: UUID preservation (40 chars), generic truncation (20 chars), fallback, Unicode alnum, TTL validation
    for client, quota, ttl in [
        ("studio-app", "tier-1", None),
        ("usr-550e8400-e29b-41d4-a716-446655440000", "pro", 3600),
        ("usr-550E8400-E29B-41D4-A716-446655440000", "pro", None),
        ("a-very-long-client-name-exceeding-twenty-chars", "very-long-quota-name-12345", None),
        ("!!!@@@###", "$$$", None),
        ("café_client", "tier-α", 60),
        ("guest", "guest", 0),
        ("guest", "guest", -5),
        ("guest", "guest", True),
        ("guest", "guest", 1.5),
        ("guest", "guest", "60"),
    ]:
        rows.append(
            {
                "op": "generate",
                "client": client,
                "quota": quota,
                "ttl_seconds": ttl,
                "entropy": ENT,
                "now_s": 1700000000,
                "env": env_ok,
            }
        )
    # Missing signing secret -> RuntimeError
    rows.append({"op": "generate", "client": "x", "quota": "y", "entropy": ENT, "now_s": 1700000000, "env": {}})

    # 3. verify_key: valid, bad prefix, missing dash, bad part count, bad sig, short legacy sig, missing secret
    k_machine = sign(SEC, f"worker.standard.{ENT}")
    k_machine_exp = sign(SEC, f"worker.standard.{ENT}.1700000600")
    k_guest_exp = sign(SEC, f"guest.guest.{ENT}.1700000600")
    k_usr_noexp = sign(SEC, f"usr-abcdef012345.pro.{ENT}")
    k_usr_exp = sign(SEC, f"usr-abcdef012345.pro.{ENT}.1700000600")
    k_admin_noexp = sign(SEC, f"studio-admin.unlimited.{ENT}")
    k_apikey_noexp = sign(SEC, f"api-key.tier1.{ENT}")
    k_apikey_exp = sign(SEC, f"api-key.tier1.{ENT}.1700000600")
    # UB-120(b): exp_claim with underscores & leading '+'
    k_exp_weird = sign(SEC, f"worker.standard.{ENT}.+1_700_000_600")
    k_exp_bad = sign(SEC, f"worker.standard.{ENT}.notanint")
    k_short_sig = f"sk-supreme-worker.standard.{ENT}-abcdef123456"

    for key in [
        "",
        "not-a-key",
        "sk-supreme-nodash",
        sign(SEC, "only.two"),
        sign(SEC, "a.b.c.d.e"),
        k_short_sig,
        k_machine[:-1] + ("0" if k_machine[-1] != "0" else "1"),
        k_machine,
        k_machine_exp,
        k_exp_weird,
        k_exp_bad,
        k_guest_exp,
    ]:
        rows.append({"op": "verify", "key": key, "now_s": 1700000599, "env": env_ok})

    # Expiry exact boundary (<= now_s -> None)
    rows.append({"op": "verify", "key": k_machine_exp, "now_s": 1700000600, "env": env_ok})
    rows.append({"op": "verify", "key": k_machine_exp, "now_s": 1700000601, "env": env_ok})
    # Missing secret -> None
    rows.append({"op": "verify", "key": k_machine, "now_s": 1700000000, "env": {}})

    # Server-state checks for session & api-key:
    # - Legacy session without exp: accepted in dev (UB-120b), rejected in production/staging
    rows.append({"op": "verify", "key": k_usr_noexp, "now_s": 1700000000, "check_server_state": True, "env": env_ok})
    rows.append({"op": "verify", "key": k_admin_noexp, "now_s": 1700000000, "check_server_state": True, "env": env_ok})
    rows.append({"op": "verify", "key": k_usr_noexp, "now_s": 1700000000, "check_server_state": True, "env": {**env_ok, "ENVIRONMENT": "production"}})
    rows.append({"op": "verify", "key": k_admin_noexp, "now_s": 1700000000, "check_server_state": True, "env": {**env_ok, "APP_ENV": "staging"}})
    rows.append({"op": "verify", "key": k_usr_noexp, "now_s": 1700000000, "check_server_state": False, "env": {**env_ok, "ENV": "prod"}})
    # - Session with exp: requires active_session=True & db_error=False
    rows.append({"op": "verify", "key": k_usr_exp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"active_session": False}})
    rows.append({"op": "verify", "key": k_usr_exp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"active_session": True}})
    rows.append({"op": "verify", "key": k_usr_exp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"active_session": True, "db_error": True}})
    # - API key without exp: ALWAYS rejected when check_server_state=True (even in dev!)
    rows.append({"op": "verify", "key": k_apikey_noexp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"has_api_key_auth": True, "api_key_type": "unified"}})
    rows.append({"op": "verify", "key": k_apikey_noexp, "now_s": 1700000100, "check_server_state": False, "env": env_ok})
    # - API key with exp: requires has_api_key_auth=True & attaches api_key_auth
    rows.append({"op": "verify", "key": k_apikey_exp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"has_api_key_auth": False}})
    rows.append({"op": "verify", "key": k_apikey_exp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"has_api_key_auth": True, "api_key_type": "task-coding"}})
    rows.append({"op": "verify", "key": k_apikey_exp, "now_s": 1700000100, "check_server_state": True, "env": env_ok, "server_state": {"has_api_key_auth": True, "api_key_type": "task-coding", "db_error": True}})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Deterministic corpus generator for M33 `gateway_security_policies` parity."""
from __future__ import annotations

import hashlib
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "gateway_security_policies.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. RBAC (all 4 roles, case sensitivity, permissions matrix, fail-closed)
    for val in ["owner", "admin", "operator", "viewer", "OWNER", "ADMIN", "superuser", ""]:
        rows.append({"op": "role_for", "value": val})
    for role, perm in [
        ("owner", "read"),
        ("owner", "manage_keys"),
        ("admin", "delete"),
        ("operator", "write"),
        ("operator", "approve_hitl"),
        ("operator", "delete"),
        ("viewer", "read"),
        ("viewer", "write"),
        ("ADMIN", "read"),
        ("ghost", "read"),
    ]:
        rows.append({"op": "has_permission", "role": role, "permission": perm})

    # 2. api_key_contract: reject_unsupported_byok_input (incl. UB-150b whitespace bypass & 422/501)
    for body in [
        {},
        {"secret": None, "rawSecret": ""},
        {"secret": "   "},  # UB-150b: whitespace ignored
        {"secret": "sk-openai-123"},
        {"rawSecret": "  sk-anthropic-456  "},
        {"secret": 0},      # non-str -> 422
        {"rawSecret": True},
        {"secret": "", "rawSecret": ["bad"]},
    ]:
        rows.append({"op": "reject_byok", "body": body})

    # 3. api_key_contract: is_gateway_managed_key (incl. UB-150b empty provider & negative expires_at & float rateLimit)
    valid_rec = {
        "provider": "SupremeAI",
        "id": "k_" + "0123456789abcdef" * 2,
        "token_hash": "a" * 64,
        "expires_at": 1700000000,
        "scopes": ["chat", "models"],
        "rateLimitRpm": 60,
    }
    rows.append({"op": "is_managed_key", "record": valid_rec})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "provider": ""}})        # UB-150b defaults to supremeai
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "provider": "openai"}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "id": "k_" + "A" * 32}})  # uppercase rejected
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "token_hash": "a" * 63}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "expires_at": True}})    # bool rejected
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "expires_at": -5.5}})    # UB-150b negative float accepted!
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "scopes": ["chat", 1]}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "rateLimitRpm": 60.0}})  # float rejected (type is int)
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "rateLimitRpm": 0}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "rateLimitRpm": 60000}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "rateLimitRpm": 60001}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "secret_ciphertext": "enc"}})
    rows.append({"op": "is_managed_key", "record": {**valid_rec, "secret_ciphertext": ""}})

    # 4. legacy_password_digest + password_hashing (needs_rehash UB-150a + verify_password)
    salt = "salt123"
    pw = "CorrectHorseBatteryStaple!"
    good_dig = hashlib.sha256(f"{salt}:{pw}".encode()).hexdigest()
    rows.append({"op": "verify_legacy", "password": pw, "salt": salt, "digest": good_dig})
    rows.append({"op": "verify_legacy", "password": "wrong", "salt": salt, "digest": good_dig})
    rows.append({"op": "verify_legacy", "password": "পাসওয়ার্ড", "salt": "s", "digest": hashlib.sha256("s:পাসওয়ার্ড".encode()).hexdigest()})

    s16 = "aa" * 16
    s16_sp = " ".join(["aa"] * 16)
    d32 = "bb" * 32
    for stored in [
        "",
        f"{salt}${good_dig}",
        f"scrypt$16384$8$1${s16}${d32}",
        f"scrypt$+16_384$8$1${s16_sp}${d32}",  # UB-150a: needs_rehash == False!
        f"scrypt$16384$8$1$a a{'aa'*15}${d32}",  # space inside byte pair -> ValueError -> True
        f"scrypt$8192$8$1${s16}${d32}",
        f"scrypt$16384$16$1${s16}${d32}",
        f"scrypt$16384$8$2${s16}${d32}",
        f"scrypt$16384$8$1${'aa'*15}${d32}",
        f"argon2$16384$8$1${s16}${d32}",
    ]:
        rows.append({"op": "needs_rehash", "stored": stored})

    for pw_in, stored in [
        (pw, f"{salt}${good_dig}"),
        ("nope", f"{salt}${good_dig}"),
        (pw, ""),
        (pw, "onlyonepart"),
        (pw, f"scrypt$16384$8$1${s16}${d32}"),
        (pw, f"scrypt$12$8$1${s16}${d32}"),          # non-power-of-two n -> reject
        (pw, f"scrypt$2097152$8$1${s16}${d32}"),     # n > MAX_N -> reject
        (pw, f"scrypt$16384$33$1${s16}${d32}"),      # r > MAX_R -> reject
        (pw, f"scrypt$16384$8$17${s16}${d32}"),      # p > MAX_P -> reject
        (pw, f"scrypt$16384$8$1$${d32}"),            # empty salt -> reject
    ]:
        rows.append({"op": "verify_password", "password": pw_in, "stored": stored})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

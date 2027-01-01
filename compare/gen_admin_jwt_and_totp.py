#!/usr/bin/env python3
"""Generate JSONL parity corpus for M49 `admin_jwt_and_totp`."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import struct
from pathlib import Path


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _sign_raw_jwt(header_b64: str, payload_obj: dict, secret: str) -> str:
    p_b64 = _b64u(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    si = f"{header_b64}.{p_b64}".encode("ascii")
    sig = _b64u(hmac.new(secret.encode("utf-8"), si, hashlib.sha256).digest())
    return f"{header_b64}.{p_b64}.{sig}"


def _totp_code(b32_secret: str, step: int) -> str:
    key = base64.b32decode(b32_secret.strip().upper() + "=" * ((8 - len(b32_secret.strip()) % 8) % 8))
    h = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    off = h[19] & 15
    num = struct.unpack(">I", h[off : off + 4])[0] & 0x7FFFFFFF
    return f"{num % 1000000:06d}"


def _make_keygen(client: str, quota: str, entropy: str, exp: int, secret: str) -> str:
    payload = f"{client}.{quota}.{entropy}.{exp}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"sk-supreme-{payload}-{sig}"


def main() -> None:
    jwt_secret = "jwt-test-secret-49-super-strong!!"
    kg_secret = "keygen-test-secret-49-strong"
    now_s = 1700000000

    valid_admin_jwt = _sign_raw_jwt(
        _b64u(b'{"alg":"HS256","typ":"JWT"}'),
        {
            "sub": "admin-root-001", "uid": "admin-root-001", "email": "boss@supremeai.io",
            "role": "admin", "type": "access", "iss": "supremeai-gateway",
            "aud": "supremeai-admin", "iat": now_s, "exp": now_s + 3600, "jti": "jti-admin-1",
        },
        jwt_secret,
    )
    # UB-176a: non-JSON / alg=none header accepted when HMAC matches!
    alg_none_jwt = _sign_raw_jwt(
        "not-even-json",
        {
            "sub": "u1", "uid": "u1", "email": "x@y.com", "role": "admin",
            "type": "access", "iss": "supremeai-gateway", "aud": "supremeai-admin",
            "iat": now_s, "exp": now_s + 3600, "jti": "jti-algnone",
        },
        jwt_secret,
    )
    # UB-176a: len(sig_b64) % 4 == 1 crashes outside try/except!
    crash_sig_jwt = valid_admin_jwt.rsplit(".", 1)[0] + ".A"
    expired_jwt = _sign_raw_jwt(
        _b64u(b'{"alg":"HS256","typ":"JWT"}'),
        {
            "sub": "u1", "uid": "u1", "email": "a@b.com", "role": "admin",
            "type": "access", "iss": "supremeai-gateway", "aud": "supremeai-admin",
            "iat": now_s - 7200, "exp": now_s, "jti": "jti-exp",
        },
        jwt_secret,
    )
    bool_exp_jwt = _sign_raw_jwt(
        _b64u(b'{"alg":"HS256","typ":"JWT"}'),
        {
            "sub": "u1", "uid": "u1", "email": "a@b.com", "role": "admin",
            "type": "access", "iss": "supremeai-gateway", "aud": "supremeai-admin",
            "iat": now_s, "exp": True, "jti": "jti-boolexp",
        },
        jwt_secret,
    )
    wrong_iss_jwt = _sign_raw_jwt(
        _b64u(b'{"alg":"HS256","typ":"JWT"}'),
        {
            "sub": "u1", "uid": "u1", "email": "a@b.com", "role": "admin",
            "type": "access", "iss": "core-auth", "aud": "supremeai-admin",
            "iat": now_s, "exp": now_s + 3600, "jti": "jti-iss",
        },
        jwt_secret,
    )
    trusted_jwt = _sign_raw_jwt(
        _b64u(b'{"alg":"HS256","typ":"JWT"}'),
        {
            "sub": "admin-root-001", "uid": "admin-root-001", "email": "boss@supremeai.io",
            "type": "trusted_browser", "browser_id": "br-01",
            "iat": now_s, "exp": now_s + 86400 * 7, "jti": "jti-tb-1",
        },
        jwt_secret,
    )
    trusted_hash = hashlib.sha256(trusted_jwt.encode("ascii")).hexdigest()
    tenant_jwt = _sign_raw_jwt(
        _b64u(b'{"alg":"HS256","typ":"JWT"}'),
        {
            "sub": "t1", "uid": "t1", "email": "ten@acme.io", "role": "tenant_admin",
            "type": "access", "iss": "supremeai-gateway", "aud": "supremeai-admin",
            "iat": now_s, "exp": now_s + 3600, "jti": "jti-ten-1", "tenant_id": "acme_corp-01",
        },
        jwt_secret,
    )

    kg_unlimited_nonadmin = _make_keygen("partner-bot", "unlimited", "0123456789abcdef", now_s + 3600, kg_secret)
    kg_normal = _make_keygen("regular-user", "standard", "0123456789abcdef", now_s + 3600, kg_secret)

    rfc_secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    short_unpadded_secret = "JBSWY3DPEHPK3PXP"  # 16 chars
    unpadded_10 = "MZXW6YTBOI"  # 10 chars (needs 6 '=' padding!)
    code_now = _totp_code(unpadded_10, now_s // 30)
    code_prev = _totp_code(unpadded_10, (now_s // 30) - 1)
    code_next = _totp_code(unpadded_10, (now_s // 30) + 1)
    code_far = _totp_code(unpadded_10, (now_s // 30) + 2)

    ops: list[dict] = [
        # 1. hash_trusted_token & cookie_settings (UB-176d) & get_jwt_secret
        {"op": "hash_trusted_token", "token": "abc.def.ghi"},
        {"op": "hash_trusted_token", "token": "non-ascii-\u09ac"},
        {"op": "cookie_settings", "env": None},
        {"op": "cookie_settings", "env": "production"},
        {"op": "cookie_settings", "env": "staging"},
        {"op": "cookie_settings", "env": " production "},  # UB-176d: not stripped -> insecure lax!
        {"op": "cookie_settings", "env": "local"},
        {"op": "get_jwt_secret", "admin_jwt_secret": "   ", "sup_jwt_secret": "s2", "jwt_secret": "", "master_key": "", "api_signing_secret": "", "env": "production"},
        {"op": "get_jwt_secret", "admin_jwt_secret": "", "sup_jwt_secret": "", "jwt_secret": "", "master_key": "", "api_signing_secret": "", "env": "dev"},
        {"op": "get_jwt_secret", "admin_jwt_secret": "", "sup_jwt_secret": "", "jwt_secret": "", "master_key": "", "api_signing_secret": "", "env": "production"},

        # 2. Deterministic HS256 JWT issuance (byte-for-byte parity!)
        {"op": "issue_admin_jwt", "uid": "admin-root-001", "email": "boss@supremeai.io", "role": "admin", "expiry_hours": 24, "tenant_id": None, "now_s": now_s, "jti": "00112233445566778899aabbccddeeff", "secret": jwt_secret},
        {"op": "issue_admin_jwt", "uid": "u-ten", "email": "t@acme.io", "role": "tenant_admin", "expiry_hours": 12, "tenant_id": "acme-1", "now_s": now_s, "jti": "ffeeddccbbaa99887766554433221100", "secret": jwt_secret},
        {"op": "issue_trusted_browser_jwt", "uid": "admin-root-001", "email": "boss@supremeai.io", "days": 7, "now_s": now_s, "browser_id": "br-deadbeef", "jti": "jti-tb-01", "secret": jwt_secret},

        # 3. verify_admin_jwt (valid + UB-176a alg-none + crash sig + expiry + bool exp + iss + revoked + fail-closed)
        {"op": "verify_admin_jwt", "token": valid_admin_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": alg_none_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": crash_sig_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": expired_jwt, "secret": jwt_secret, "now_s": now_s, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": bool_exp_jwt, "secret": jwt_secret, "now_s": now_s, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": wrong_iss_jwt, "secret": jwt_secret, "now_s": now_s, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": valid_admin_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": ["jti-admin-1"], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": valid_admin_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "fail_closed_no_redis": True},
        {"op": "verify_admin_jwt", "token": trusted_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "fail_closed_no_redis": False},
        {"op": "verify_admin_jwt", "token": "only.two", "secret": jwt_secret, "now_s": now_s, "revoked_jtis": [], "fail_closed_no_redis": False},

        # 4. is_admin_token (UB-176d unlimited quota non-admin + case-sensitive Bearer) & verify_trusted_browser_token
        {"op": "is_admin_token", "token": f"Bearer {valid_admin_jwt}", "jwt_secret": jwt_secret, "keygen_secret": kg_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "is_admin_token", "token": f"bearer {valid_admin_jwt}", "jwt_secret": jwt_secret, "keygen_secret": kg_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "is_admin_token", "token": kg_unlimited_nonadmin, "jwt_secret": jwt_secret, "keygen_secret": kg_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "is_admin_token", "token": kg_normal, "jwt_secret": jwt_secret, "keygen_secret": kg_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "verify_trusted_browser_token", "token": trusted_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "valid_db_hashes": [trusted_hash]},
        {"op": "verify_trusted_browser_token", "token": trusted_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "valid_db_hashes": []},
        {"op": "verify_trusted_browser_token", "token": valid_admin_jwt, "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "valid_db_hashes": [hashlib.sha256(valid_admin_jwt.encode("ascii")).hexdigest()]},

        # 5. RFC 6238 TOTP & provisioning URI (UB-176b)
        {"op": "build_provisioning_uri", "email": "admin+ops@supremeai.io", "secret": short_unpadded_secret},
        {"op": "check_totp", "otp": "287082", "base32_secret": rfc_secret, "now_s": 59},
        {"op": "check_totp", "otp": f" {code_now} ", "base32_secret": unpadded_10.lower(), "now_s": now_s},
        {"op": "check_totp", "otp": code_prev, "base32_secret": unpadded_10, "now_s": now_s},
        {"op": "check_totp", "otp": code_next, "base32_secret": unpadded_10, "now_s": now_s},
        {"op": "check_totp", "otp": code_far, "base32_secret": unpadded_10, "now_s": now_s},
        {"op": "check_totp", "otp": "12345", "base32_secret": unpadded_10, "now_s": now_s},
        {"op": "check_totp", "otp": "123456", "base32_secret": "NOT!BASE32", "now_s": now_s},

        # 6. Admin emails (UB-176c), password, tenant_id, bearer guards
        {"op": "get_admin_emails", "admin_emails": "B@x.com, a@x.com , ", "admin_email": "c@x.com", "login_email": "", "bootstrap_email": "", "env": "production"},
        # UB-176c: whitespace-only ADMIN_EMAILS shadows ADMIN_EMAIL, AND staging allows bootstrap!
        {"op": "get_admin_emails", "admin_emails": "   ", "admin_email": "real@x.com", "login_email": "", "bootstrap_email": "dev@local.io", "env": "staging"},
        {"op": "get_admin_emails", "admin_emails": "", "admin_email": "", "login_email": "", "bootstrap_email": "dev@local.io", "env": "production"},
        {"op": "primary_admin_email", "admin_email": "single@x.com", "admin_emails": "multi1@x.com,multi2@x.com", "login_email": "login@x.com"},
        {"op": "primary_admin_email", "admin_email": "   ", "admin_emails": " , Second@X.COM ", "login_email": ""},
        {"op": "verify_password", "provided": "s3cr3t", "sup_admin_pass": "s3cr3t", "admin_pass": "other"},
        {"op": "verify_password", "provided": "admin123", "sup_admin_pass": "", "admin_pass": ""},
        {"op": "clean_tenant_id", "value": "  acme_corp-01  "},
        {"op": "clean_tenant_id", "value": "_leading_underscore"},
        {"op": "clean_tenant_id", "value": "a" * 129},
        {"op": "clean_tenant_id", "value": "ten\u00e9nt"},
        {"op": "clean_tenant_id", "value": None},
        {"op": "require_tenant_admin", "authorization": f"Bearer {tenant_jwt}", "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "require_tenant_admin", "authorization": f"Bearer {valid_admin_jwt}", "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "require_tenant_admin", "authorization": f"Bearer {trusted_jwt}", "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "require_tenant_admin", "authorization": f" Bearer {tenant_jwt}", "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": []},
        {"op": "require_platform_owner", "authorization": f"Bearer {valid_admin_jwt}", "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "allowed_emails": ["BOSS@SUPREMEAI.IO"]},
        {"op": "require_platform_owner", "authorization": f"Bearer {valid_admin_jwt}", "secret": jwt_secret, "now_s": now_s + 10, "revoked_jtis": [], "allowed_emails": ["other@supremeai.io"]},
    ]

    out_path = Path(__file__).resolve().parent / "corpus" / "admin_jwt_and_totp.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for op in ops:
            fh.write(json.dumps(op, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {len(ops)} ops to {out_path}")


if __name__ == "__main__":
    main()

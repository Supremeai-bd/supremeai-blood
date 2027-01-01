#!/usr/bin/env python3
"""Python reference runner for M49 `admin_jwt_and_totp` parity."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SVC_DIR = ROOT / "reference" / "python" / "gateway_pkg" / "service"


def _load_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _install_stubs():
    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = ""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class APIRouter:
        def __init__(self, *a, **kw):
            pass
        def post(self, *a, **kw):
            return lambda fn: fn
        def get(self, *a, **kw):
            return lambda fn: fn
        def delete(self, *a, **kw):
            return lambda fn: fn

    class _Status:
        HTTP_401_UNAUTHORIZED = 401
        HTTP_403_FORBIDDEN = 403
        HTTP_503_SERVICE_UNAVAILABLE = 503

    fa = types.ModuleType("fastapi")
    fa.APIRouter = APIRouter
    fa.Header = lambda *a, **kw: None
    fa.HTTPException = HTTPException
    fa.Request = object
    fa.Response = object
    fa.status = _Status
    sys.modules["fastapi"] = fa

    pd = types.ModuleType("pydantic")
    class BaseModel:
        pass
    pd.BaseModel = BaseModel
    pd.Field = lambda *a, **kw: None
    sys.modules["pydantic"] = pd

    gw = types.ModuleType("gateway")
    gw.__path__ = [str(SVC_DIR.parent)]
    svc = types.ModuleType("gateway.service")
    svc.__path__ = [str(SVC_DIR)]
    sys.modules["gateway"] = gw
    sys.modules["gateway.service"] = svc

    uss = types.ModuleType("gateway.service.user_store_security")
    uss.gateway_session_is_active = lambda entropy, key: True
    uss.api_key_auth_record = lambda entropy, key: None
    sys.modules["gateway.service.user_store_security"] = uss

    kg = _load_file("gateway.service.keygen", SVC_DIR / "keygen.py")
    aa = _load_file("gateway.service.admin_auth", SVC_DIR / "admin_auth.py")
    return HTTPException, kg, aa


def _dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def main() -> None:
    HTTPException, kg, aa = _install_stubs()
    now_clock = [1700000000.0]
    aa.time = types.SimpleNamespace(time=lambda: now_clock[0], monotonic=lambda: now_clock[0])
    kg.time = types.SimpleNamespace(time=lambda: now_clock[0])

    revoked_set: set[str] = set()
    fail_closed_flag = [False]
    aa._admin_jti_revoked = lambda jti: fail_closed_flag[0] or (jti in revoked_set)

    valid_db_hashes: set[str] = set()
    aa.get_valid_trusted_browser = lambda h: {"hash": h} if h in valid_db_hashes else None

    secret_env_keys = (
        "SUPREMEAI_ADMIN_JWT_SECRET",
        "SUPREMEAI_JWT_SECRET",
        "JWT_SECRET",
        "SUPREMEAI_MASTER_KEY",
        "API_KEY_SIGNING_SECRET",
        "ENV",
        "ADMIN_EMAILS",
        "ADMIN_EMAIL",
        "SUPREMEAI_ADMIN_LOGIN_EMAIL",
        "SUPREMEAI_ADMIN_BOOTSTRAP_EMAIL",
        "SUPREMEAI_ADMIN_PASSWORD",
        "ADMIN_PASSWORD",
    )

    def _clear_envs():
        aa._vault_cache.clear()
        aa._vault_misses.clear()
        aa._vault_promoted.clear()
        for k in secret_env_keys:
            os.environ.pop(k, None)

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]
        _clear_envs()

        if op == "hash_trusted_token":
            try:
                print(_dumps({"ok": True, "hash": aa._hash_trusted_token(req.get("token", ""))}))
            except UnicodeEncodeError:
                print(_dumps({"ok": False}))
            continue

        if op == "cookie_settings":
            if req.get("env") is not None:
                os.environ["ENV"] = req["env"]
            sec, ss = aa._get_cookie_secure_settings()
            print(_dumps({"secure": sec, "samesite": ss}))
            continue

        if op == "get_jwt_secret":
            mapping = {
                "admin_jwt_secret": "SUPREMEAI_ADMIN_JWT_SECRET",
                "sup_jwt_secret": "SUPREMEAI_JWT_SECRET",
                "jwt_secret": "JWT_SECRET",
                "master_key": "SUPREMEAI_MASTER_KEY",
                "api_signing_secret": "API_KEY_SIGNING_SECRET",
                "env": "ENV",
            }
            for k, ek in mapping.items():
                if req.get(k):
                    os.environ[ek] = req[k]
            try:
                s = aa.get_jwt_secret()
                print(_dumps({"ok": True, "status": 200, "secret": s}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        if op == "issue_admin_jwt":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["secret"]
            now_clock[0] = float(req["now_s"])
            orig_uuid4 = aa.uuid.uuid4
            aa.uuid.uuid4 = lambda: types.SimpleNamespace(hex=req["jti"])
            try:
                tok = aa.issue_admin_jwt(
                    req["uid"], req["email"], role=req.get("role", "admin"),
                    expiry_hours=int(req.get("expiry_hours", 24)),
                    tenant_id=req.get("tenant_id"),
                )
            finally:
                aa.uuid.uuid4 = orig_uuid4
            print(_dumps({"token": tok}))
            continue

        if op == "issue_trusted_browser_jwt":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["secret"]
            now_clock[0] = float(req["now_s"])
            orig_uuid4 = aa.uuid.uuid4
            orig_save = aa.save_trusted_browser
            aa.save_trusted_browser = None
            ids = iter([req["browser_id"], req["jti"]])
            aa.uuid.uuid4 = lambda: types.SimpleNamespace(hex=next(ids))
            try:
                tok, _bid = aa.issue_trusted_browser_token(req["uid"], req["email"], days=int(req.get("days", 7)))
            finally:
                aa.uuid.uuid4 = orig_uuid4
                aa.save_trusted_browser = orig_save
            print(_dumps({"token": tok}))
            continue

        if op == "verify_admin_jwt":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["secret"]
            now_clock[0] = float(req["now_s"])
            revoked_set.clear()
            revoked_set.update(req.get("revoked_jtis", []))
            fail_closed_flag[0] = bool(req.get("fail_closed_no_redis", False))
            try:
                p = aa.verify_admin_jwt(req["token"])
                print(_dumps({"ok": True, "status": 200, "uid": p.get("uid", ""), "email": p.get("email", ""), "role": p.get("role", ""), "type": p.get("type", ""), "jti": p.get("jti", "")}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "crash": False, "detail": exc.detail}))
            except Exception:
                print(_dumps({"ok": False, "status": 500, "crash": True}))
            continue

        if op == "is_admin_token":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["jwt_secret"]
            os.environ["SUPREMEAI_MASTER_KEY"] = req["keygen_secret"]
            os.environ["ENV"] = "test"
            now_clock[0] = float(req["now_s"])
            revoked_set.clear()
            revoked_set.update(req.get("revoked_jtis", []))
            fail_closed_flag[0] = False
            print(_dumps({"is_admin": aa.is_admin_token(req["token"], verify_key_fn=kg.verify_key)}))
            continue

        if op == "verify_trusted_browser_token":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["secret"]
            now_clock[0] = float(req["now_s"])
            revoked_set.clear()
            revoked_set.update(req.get("revoked_jtis", []))
            fail_closed_flag[0] = False
            valid_db_hashes.clear()
            valid_db_hashes.update(req.get("valid_db_hashes", []))
            res = aa.verify_trusted_browser_token(req["token"])
            if res is None:
                print(_dumps({"valid": False}))
            else:
                print(_dumps({"valid": True, "email": res.get("email", ""), "jti": res.get("jti", "")}))
            continue

        if op == "build_provisioning_uri":
            print(_dumps({"uri": aa.build_provisioning_uri(req["email"], req["secret"])}))
            continue

        if op == "check_totp":
            now_clock[0] = float(req["now_s"])
            print(_dumps({"valid": aa.check_totp(req["otp"], req["base32_secret"])}))
            continue

        if op == "get_admin_emails":
            if req.get("admin_emails"):
                os.environ["ADMIN_EMAILS"] = req["admin_emails"]
            if req.get("admin_email"):
                os.environ["ADMIN_EMAIL"] = req["admin_email"]
            if req.get("login_email"):
                os.environ["SUPREMEAI_ADMIN_LOGIN_EMAIL"] = req["login_email"]
            if req.get("bootstrap_email"):
                os.environ["SUPREMEAI_ADMIN_BOOTSTRAP_EMAIL"] = req["bootstrap_email"]
            if req.get("env") is not None:
                os.environ["ENV"] = req["env"]
            print(_dumps(sorted(aa._get_admin_emails())))
            continue

        if op == "primary_admin_email":
            if req.get("admin_email"):
                os.environ["ADMIN_EMAIL"] = req["admin_email"]
            if req.get("admin_emails"):
                os.environ["ADMIN_EMAILS"] = req["admin_emails"]
            if req.get("login_email"):
                os.environ["SUPREMEAI_ADMIN_LOGIN_EMAIL"] = req["login_email"]
            print(_dumps({"email": aa.primary_admin_email()}))
            continue

        if op == "verify_password":
            if req.get("sup_admin_pass"):
                os.environ["SUPREMEAI_ADMIN_PASSWORD"] = req["sup_admin_pass"]
            if req.get("admin_pass"):
                os.environ["ADMIN_PASSWORD"] = req["admin_pass"]
            print(_dumps({"ok": aa._verify_password(req["provided"])}))
            continue

        if op == "clean_tenant_id":
            print(_dumps(aa._clean_tenant_id(req.get("value"))))
            continue

        if op == "require_tenant_admin":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["secret"]
            now_clock[0] = float(req["now_s"])
            revoked_set.clear()
            revoked_set.update(req.get("revoked_jtis", []))
            fail_closed_flag[0] = False
            try:
                claims, tid = aa._require_tenant_admin(req.get("authorization"))
                print(_dumps({"ok": True, "status": 200, "tenant_id": tid, "email": claims.get("email", "")}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        if op == "require_platform_owner":
            os.environ["SUPREMEAI_ADMIN_JWT_SECRET"] = req["secret"]
            os.environ["ADMIN_EMAILS"] = ",".join(req.get("allowed_emails", []))
            now_clock[0] = float(req["now_s"])
            revoked_set.clear()
            revoked_set.update(req.get("revoked_jtis", []))
            fail_closed_flag[0] = False
            try:
                claims = aa._require_platform_owner(req.get("authorization"))
                print(_dumps({"ok": True, "status": 200, "email": str(claims.get("email") or "").strip().lower()}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        print(_dumps({"error": f"unknown_op:{op}"}))


if __name__ == "__main__":
    main()

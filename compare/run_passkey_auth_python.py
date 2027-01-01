#!/usr/bin/env python3
"""Python reference runner for M48 `passkey_auth` & `passkey_store` parity."""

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
    # Minimal fastapi / pydantic / httpx stubs so vendored modules run in stdlib-only CI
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

    class Request:
        def __init__(self, headers=None):
            self.headers = headers or {}

    class Response:
        pass

    fa = types.ModuleType("fastapi")
    fa.APIRouter = APIRouter
    fa.HTTPException = HTTPException
    fa.Request = Request
    fa.Response = Response
    sys.modules["fastapi"] = fa

    pd = types.ModuleType("pydantic")
    class BaseModel:
        pass
    pd.BaseModel = BaseModel
    sys.modules["pydantic"] = pd

    hx = types.ModuleType("httpx")
    class HTTPError(Exception):
        pass
    hx.HTTPError = HTTPError
    sys.modules["httpx"] = hx

    # Wire gateway.service package pointing at vendored files
    gw = types.ModuleType("gateway")
    gw.__path__ = [str(SVC_DIR.parent)]
    svc = types.ModuleType("gateway.service")
    svc.__path__ = [str(SVC_DIR)]
    sys.modules["gateway"] = gw
    sys.modules["gateway.service"] = svc

    # Minimal supabase_settings stub reading os.environ like upstream
    ss = types.ModuleType("gateway.service.supabase_settings")
    ss.supabase_url = lambda: (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    ss.supabase_service_key = lambda: (os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    sys.modules["gateway.service.supabase_settings"] = ss

    # Minimal storage stub for passkey_store local fallback
    st = types.ModuleType("gateway.service.storage")
    st.get_user_passkey = lambda cid: None
    st.save_user_passkey = lambda *a, **kw: {}
    st.update_passkey_usage = lambda *a, **kw: None
    st.list_user_passkeys = lambda uid: []
    st.revoke_user_passkey = lambda cid, uid: False
    sys.modules["gateway.service.storage"] = st

    # Stub durable session state lookup in keygen (`gateway.service.user_store_security`)
    active_flag = [True]
    uss = types.ModuleType("gateway.service.user_store_security")
    uss.gateway_session_is_active = lambda entropy, key: active_flag[0]
    uss.api_key_auth_record = lambda entropy, key: None
    sys.modules["gateway.service.user_store_security"] = uss

    # Load real vendored keygen, auth_identity, webauthn_codec, passkey_store, passkey_auth
    kg = _load_file("gateway.service.keygen", SVC_DIR / "keygen.py")
    ai = _load_file("gateway.service.auth_identity", SVC_DIR / "auth_identity.py")
    wc = _load_file("gateway.service.webauthn_codec", SVC_DIR / "webauthn_codec.py")
    ps = _load_file("gateway.service.passkey_store", SVC_DIR / "passkey_store.py")
    pa = _load_file("gateway.service.passkey_auth", SVC_DIR / "passkey_auth.py")
    return HTTPException, Request, active_flag, kg, wc, ps, pa


def _dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def main() -> None:
    HTTPException, Request, active_flag, kg, wc, ps, pa = _install_stubs()
    now_clock = [1000.0]
    pa.time = types.SimpleNamespace(time=lambda: now_clock[0])
    ps.time = types.SimpleNamespace(time=lambda: now_clock[0])
    kg.time = types.SimpleNamespace(time=lambda: now_clock[0])

    # In-memory REST backend for passkey_store durable tests
    pk_rows: list[dict] = []

    def fake_rest(method: str, params: dict, body=None, prefer="return=representation"):
        if method == "GET":
            res = list(pk_rows)
            if "credential_id" in params:
                cid = params["credential_id"].removeprefix("eq.")
                res = [r for r in res if r["credential_id"] == cid]
            if "user_id" in params:
                uid = params["user_id"].removeprefix("eq.")
                res = [r for r in res if r["user_id"] == uid]
            if params.get("revoked") == "is.false":
                res = [r for r in res if not r["revoked"]]
            if params.get("order") == "created_at.desc":
                res.sort(key=lambda r: r["created_at"], reverse=True)
            if "limit" in params:
                res = res[: int(params["limit"])]
            return [dict(r) for r in res]
        if method == "POST":
            pk_rows.append(dict(body))
            return [dict(body)]
        if method == "PATCH":
            cid = params.get("credential_id", "").removeprefix("eq.")
            uid = params.get("user_id", "").removeprefix("eq.") if "user_id" in params else None
            only_active = params.get("revoked") == "is.false"
            matched = []
            for r in pk_rows:
                if r["credential_id"] != cid:
                    continue
                if uid is not None and r["user_id"] != uid:
                    continue
                if only_active and r["revoked"]:
                    continue
                r.update(body)
                matched.append(dict(r))
            return matched
        return []

    ps._rest = fake_rest

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "b64url_encode":
            print(_dumps({"b64": pa._b64url_encode(bytes.fromhex(req.get("hex", "")))}))
            continue

        if op == "b64url_decode":
            try:
                bs = pa._b64url_decode(req.get("s", ""))
                print(_dumps({"ok": True, "hex": bs.hex()}))
            except ValueError:
                print(_dumps({"ok": False}))
            continue

        if op == "relying_party":
            hdrs = {}
            if req.get("origin"):
                hdrs["origin"] = req["origin"]
            if req.get("has_host", True):
                hdrs["host"] = req.get("host", "")
            rp_id, origin = pa._relying_party(Request(hdrs))
            print(_dumps({"rp_id": rp_id, "origin": origin}))
            continue

        if op == "reset_challenges":
            pa._challenges.clear()
            print(_dumps({"ok": True}))
            continue

        if op == "issue_challenge":
            now_clock[0] = float(req.get("now_ts", 1000.0))
            hdrs = {}
            if req.get("origin"):
                hdrs["origin"] = req["origin"]
            if req.get("has_host", True):
                hdrs["host"] = req.get("host", "")
            pa._clean_expired_challenges()
            rp_id, origin = pa._relying_party(Request(hdrs))
            pa._challenges[req["challenge_b64"]] = pa._Challenge(
                req.get("user_id", ""), now_clock[0] + pa.CHALLENGE_TTL_SECONDS, req["ceremony"], rp_id, origin
            )
            print(_dumps({"rp_id": rp_id, "origin": origin}))
            continue

        if op == "consume_challenge":
            now_clock[0] = float(req.get("now_ts", 1000.0))
            try:
                ch, raw_bytes = pa._consume_challenge(req.get("client_data_b64", ""), req["ceremony"])
                print(_dumps({"ok": True, "status": 200, "user_id": ch.user_id, "rp_id": ch.rp_id, "raw_hex": raw_bytes.hex()}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        if op == "check_authenticator_data":
            try:
                auth = wc.parse_authenticator_data(bytes.fromhex(req.get("auth_hex", "")))
                pa._check_authenticator_data(auth, req.get("rp_id", ""))
                print(_dumps({"ok": True, "status": 200, "sign_count": auth.sign_count}))
            except wc.WebAuthnFormatError:
                print(_dumps({"ok": False, "status": 400, "detail": "Malformed authenticator assertion"}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        if op == "check_sign_counter":
            stored = int(req.get("stored_counter", 0))
            sc = int(req.get("auth_sign_count", 0))
            ok = not (sc > 0 and sc <= stored)
            print(_dumps({"ok": ok}))
            continue

        if op == "owner_from_keygen_token":
            os.environ["SUPREMEAI_MASTER_KEY"] = req.get("secret", "")
            os.environ["ENV"] = req.get("env_mode", "test")
            now_clock[0] = float(req.get("now_s", 1700000000))
            active_flag[0] = bool(req.get("active_session", True))
            print(_dumps(pa._owner_from_keygen_token(req.get("token", ""))))
            continue

        if op == "mint_session_params":
            owner = req.get("owner", "")
            if owner == pa.ADMIN_OWNER:
                print(_dumps({"ok": True, "status": 200, "client": "studio-admin", "quota": "unlimited", "role": "admin", "ttl": pa.ADMIN_SESSION_TTL_SECONDS}))
            elif pa._SUPABASE_USER_RE.fullmatch(owner):
                print(_dumps({"ok": True, "status": 200, "client": owner, "quota": "standard", "role": "user", "ttl": pa.USER_SESSION_TTL_SECONDS}))
            elif pa.is_registered_user_id(owner):
                print(_dumps({"ok": True, "status": 200, "client": f"usr-{owner}", "quota": "standard", "role": "user", "ttl": pa.USER_SESSION_TTL_SECONDS}))
            else:
                print(_dumps({"ok": False, "status": 401, "detail": "This passkey is not linked to a registered account."}))
            continue

        if op == "durable_config":
            os.environ["SUPABASE_URL"] = req.get("url", "")
            os.environ["SUPABASE_SERVICE_ROLE_KEY"] = req.get("key", "")
            print(_dumps({"durable": ps.is_durable()}))
            continue

        if op == "reset_pk_store":
            pk_rows.clear()
            os.environ["SUPABASE_URL"] = "https://demo.supabase.co"
            os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "svc-key"
            print(_dumps({"ok": True}))
            continue

        if op == "pk_save":
            now_clock[0] = float(req.get("now_ts", 1000.0))
            try:
                res = ps.save_user_passkey(
                    req["credential_id"], req["user_id"], req["role"],
                    req["public_key_spki"], req["device_name"], int(req.get("counter", 0)),
                )
                print(_dumps({"ok": True, "status": 200, "credential_id": res["credential_id"], "user_id": res["user_id"], "role": res["role"], "device_name": res["device_name"]}))
            except ps.PasskeyConflict as exc:
                print(_dumps({"ok": False, "status": 409, "detail": str(exc)}))
            continue

        if op == "pk_get":
            r = ps.get_user_passkey(req["credential_id"])
            if r is None:
                print("null")
            else:
                print(_dumps({"credential_id": r["credential_id"], "user_id": r["user_id"], "role": r["role"], "device_name": r["device_name"], "counter": r["counter"], "revoked": r["revoked"]}))
            continue

        if op == "pk_update_usage":
            now_clock[0] = float(req.get("now_ts", 1000.0))
            ps.update_passkey_usage(req["credential_id"], int(req.get("new_counter", 0)))
            print(_dumps({"ok": True}))
            continue

        if op == "pk_list":
            rows = ps.list_user_passkeys(req["user_id"])
            print(_dumps([{"credential_id": r["credential_id"], "device_name": r["device_name"]} for r in rows]))
            continue

        if op == "pk_revoke":
            ok = ps.revoke_user_passkey(req["credential_id"], req["user_id"])
            print(_dumps({"revoked": ok}))
            continue

        print(_dumps({"error": f"unknown_op:{op}"}))


if __name__ == "__main__":
    main()

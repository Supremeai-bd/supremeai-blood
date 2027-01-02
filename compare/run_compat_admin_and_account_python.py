#!/usr/bin/env python3
"""Reference Python runner for M56 compat_admin_and_account parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail=None, headers=None):
        self.status_code = status_code
        self.detail = detail
        self.headers = headers or {}


class _FakeJSONResponse:
    def __init__(self, status_code: int = 200, content=None):
        self.status_code = status_code
        self.content = content


class _FakeRouter:
    def __init__(self, *a, **kw):
        pass

    def _dec(self, *a, **kw):
        return lambda fn: fn

    get = post = put = patch = delete = _dec


def _load_modules():
    for pkg in ("gateway", "gateway.service", "gateway.service.compat"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    fa = types.ModuleType("fastapi")
    fa.APIRouter = _FakeRouter
    fa.Depends = lambda x: x
    fa.Header = lambda *a, **kw: None
    fa.HTTPException = _FakeHTTPException
    fa.Request = object
    fa.Response = object
    fa.status = types.SimpleNamespace(HTTP_401_UNAUTHORIZED=401, HTTP_403_FORBIDDEN=403, HTTP_503_SERVICE_UNAVAILABLE=503)
    sys.modules["fastapi"] = fa
    far = types.ModuleType("fastapi.responses")
    far.JSONResponse = _FakeJSONResponse
    sys.modules["fastapi.responses"] = far

    pyd = types.ModuleType("pydantic")
    pyd.BaseModel = object
    pyd.Field = lambda *a, **kw: None
    sys.modules["pydantic"] = pyd

    # Load real admin_auth for check_totp (needs minimal stubs)
    kg_stub = types.ModuleType("gateway.service.keygen")
    kg_stub.verify_key = lambda *a, **kw: None
    kg_stub.get_signing_secret = lambda: "s"
    sys.modules["gateway.service.keygen"] = kg_stub
    st_stub = types.ModuleType("gateway.service.storage")
    st_stub.get_setting = lambda k, d=None: d
    st_stub.set_setting = lambda k, v: None
    st_stub.is_token_revoked = lambda *a, **kw: False
    sys.modules["gateway.service.storage"] = st_stub
    pwd_stub = types.ModuleType("gateway.service.password_hashing")
    pwd_stub.verify_password_hash = lambda *a, **kw: False
    sys.modules["gateway.service.password_hashing"] = pwd_stub
    ri_stub = types.ModuleType("gateway.service.release_info")
    ri_stub.resolve_commit = lambda: ""
    sys.modules["gateway.service.release_info"] = ri_stub

    aa_spec = importlib.util.spec_from_file_location("gateway.service.admin_auth", str(GW / "service" / "admin_auth.py"))
    aa_mod = importlib.util.module_from_spec(aa_spec)
    sys.modules["gateway.service.admin_auth"] = aa_mod
    aa_spec.loader.exec_module(aa_mod)

    fc = types.ModuleType("gateway.service.frontend_compat")
    fc.require_github_admin = lambda: None
    fc._pending_hitl = {}
    fc.storage = st_stub
    fc._not_on_this_service = lambda f: _FakeHTTPException(501, f"{f} is not implemented on this service.")
    fc._GH_REPO = "Supremeai-bd/supremeai"
    fc._GH_TOKEN = ""
    fc._gh = lambda *a, **kw: (200, {})
    async def _local_app(hid, req):
        return {"route": "local_approved"}
    async def _local_rej(hid, req):
        return {"route": "local_rejected"}
    fc.fe_hitl_approve = _local_app
    fc.fe_hitl_reject = _local_rej
    sys.modules["gateway.service.frontend_compat"] = fc

    for name, rel in [
        ("gateway.service.compat.seam", "service/compat/seam.py"),
        ("gateway.service.compat.account", "service/compat/account.py"),
        ("gateway.service.compat.admin_console", "service/compat/admin_console.py"),
        ("gateway.service.compat.control_plane", "service/compat/control_plane.py"),
        ("gateway.service.compat.chat", "service/compat/chat.py"),
    ]:
        spec = importlib.util.spec_from_file_location(name, str(GW / rel))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return (
        aa_mod,
        sys.modules["gateway.service.compat.account"],
        sys.modules["gateway.service.compat.admin_console"],
        sys.modules["gateway.service.compat.control_plane"],
        sys.modules["gateway.service.compat.chat"],
        fc,
        st_stub,
    )


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    aa, acct, ac, cp, chat_mod, fc, st_stub = _load_modules()
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "verify_2fa":
            for k in ("SUPREMEAI_ADMIN_TOTP_SECRET", "ADMIN_TOTP_SECRET"):
                os.environ.pop(k, None)
            if req.get("sup_secret"):
                os.environ["SUPREMEAI_ADMIN_TOTP_SECRET"] = req["sup_secret"]
            if req.get("admin_secret"):
                os.environ["ADMIN_TOTP_SECRET"] = req["admin_secret"]
            now_s = int(req.get("now_s", 1700000000))
            orig_t1, orig_t2 = acct.time.time, aa.time.time
            acct.time.time = lambda: float(now_s)
            aa.time.time = lambda: float(now_s)
            class _R:
                async def json(self):
                    return req.get("body")
            try:
                res = asyncio.run(acct.fe_verify_2fa(_R()))
                if isinstance(res, _FakeJSONResponse):
                    out.append(_dump({
                        "error": res.content.get("error", ""),
                        "status_code": res.status_code,
                        "trustedUntil": None,
                        "verified": bool(res.content.get("verified")),
                    }))
                else:
                    out.append(_dump({
                        "error": "",
                        "status_code": 200,
                        "trustedUntil": res.get("trustedUntil"),
                        "verified": bool(res.get("verified")),
                    }))
            finally:
                acct.time.time = orig_t1
                aa.time.time = orig_t2
                for k in ("SUPREMEAI_ADMIN_TOTP_SECRET", "ADMIN_TOTP_SECRET"):
                    os.environ.pop(k, None)

        elif op == "admin_auth_verify":
            ek = ("ADMIN_PASSKEY", "SUPREMEAI_ADMIN_LOGIN_PASSWORD", "MCP_ADMIN_KEY")
            for k in ek:
                os.environ.pop(k, None)
            if req.get("admin_passkey"):
                os.environ["ADMIN_PASSKEY"] = req["admin_passkey"]
            if req.get("admin_login_password"):
                os.environ["SUPREMEAI_ADMIN_LOGIN_PASSWORD"] = req["admin_login_password"]
            if req.get("mcp_admin_key"):
                os.environ["MCP_ADMIN_KEY"] = req["mcp_admin_key"]
            class _R:
                async def json(self):
                    return {"passkey": req.get("passkey", "")}
            try:
                res = asyncio.run(ac.fe_admin_auth_verify(_R()))
                out.append(_dump({"detail": "", "status_code": 200, "verified": bool(res["verified"])}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "status_code": exc.status_code, "verified": False}))
            finally:
                for k in ek:
                    os.environ.pop(k, None)

        elif op == "get_safety_mode":
            st_stub.get_setting = lambda _k, _d=None: req.get("stored", "")
            out.append(_dump({"mode": cp._get_safety_mode()}))

        elif op == "set_safety_mode":
            try:
                m = cp._set_safety_mode(req.get("mode", ""))
                out.append(_dump({"detail": "", "mode": m, "ok": True, "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "mode": "", "ok": False, "status_code": exc.status_code}))

        elif op == "overview_commit":
            sha = req.get("git_sha", "")
            out.append(_dump({"provenanceMissing": not sha, "sha": sha[:7] or "unknown"}))

        elif op == "tower_config":
            ek = ("RENDER_MCP_URL", "MCP_TOWER_URL", "MCP_ADMIN_KEY", "MCP_API_KEY")
            for k in ek:
                os.environ.pop(k, None)
            if req.get("render_mcp"):
                os.environ["RENDER_MCP_URL"] = req["render_mcp"]
            if req.get("mcp_tower"):
                os.environ["MCP_TOWER_URL"] = req["mcp_tower"]
            if req.get("mcp_admin_key"):
                os.environ["MCP_ADMIN_KEY"] = req["mcp_admin_key"]
            if req.get("mcp_api_key"):
                os.environ["MCP_API_KEY"] = req["mcp_api_key"]
            base, token = cp._tower_approval_config()
            for k in ek:
                os.environ.pop(k, None)
            out.append(_dump({"base": base, "token": token}))

        elif op == "normalize_tower":
            raw_v = req.get("raw")
            rows = (
                (raw_v.get("pending") or raw_v.get("approvals") or raw_v.get("items") or [])
                if isinstance(raw_v, dict)
                else (raw_v if isinstance(raw_v, list) else [])
            )
            tickets = []
            for item in rows:
                if not isinstance(item, dict):
                    continue
                rid = str(item.get("id") or item.get("requestId") or "").strip()
                if not rid:
                    continue
                tickets.append({
                    "actionType": str(item.get("tool") or item.get("action") or "tower_approval"),
                    "blastRadius": str(item.get("target") or item.get("path") or "MCP Tower guarded action"),
                    "createdAt": str(item.get("createdAt") or item.get("timestamp") or ""),
                    "dryRunDiff": str(item.get("summary") or ""),
                    "id": rid,
                    "reason": str(item.get("reason") or item.get("summary") or item.get("description") or rid),
                    "requestedBy": str(item.get("requestedBy") or item.get("actor") or item.get("clientId") or "mcp-agent"),
                    "riskLevel": str(item.get("riskLevel") or item.get("risk") or "high").lower(),
                    "status": str(item.get("status") or "pending").lower(),
                })
            out.append(_dump({"tickets": tickets}))

        elif op == "cp_hitl_route":
            fc._pending_hitl.clear()
            if req.get("local_exists"):
                fc._pending_hitl[req["hid"]] = {"id": req["hid"], "status": "pending"}
            orig_res = cp._resolve_tower_approval
            async def _fake_tower(_hid, dec, _r):
                return {"route": f"tower_{dec}"}
            cp._resolve_tower_approval = _fake_tower
            class _R:
                async def json(self):
                    return req.get("body")
            try:
                res = asyncio.run(cp.cp_hitl_resolve(req["hid"], _R()))
                out.append(_dump({"detail": "", "ok": True, "route": res["route"], "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "ok": False, "route": "", "status_code": exc.status_code}))
            finally:
                cp._resolve_tower_approval = orig_res

        elif op == "chat_title":
            class _R:
                async def json(self):
                    return {"messages": req.get("messages", [])}
            res = asyncio.run(chat_mod.fe_chat_title(_R()))
            out.append(_dump({"title": res["title"]}))

        elif op == "gh_defaults":
            b = req.get("body") or {}
            out.append(_dump({
                "approve_body": str(b.get("body", "Approved via SupremeAI admin dashboard")),
                "dispatch_ref": str(b.get("ref", "main")),
                "merge_method": str(b.get("merge_method", "squash")),
            }))

        elif op == "tower_step_up_header":
            code = (
                (req.get("x_mcp_step_up") or "").strip()
                or (req.get("x_mcp_totp") or "").strip()
                or (req.get("x_step_up_code") or "").strip()
            )
            out.append(_dump({"code": code}))

        elif op == "admin_slot_state":
            cu = float(req.get("cooldown_until", 0.0))
            now = float(req.get("now", 0.0))
            rem = req.get("remaining_free")
            rec = bool(req.get("recovering", False))
            if now < cu:
                st = "cooling_down"
            elif rem is not None and int(rem) <= 0:
                st = "quota_exhausted"
            elif rec:
                st = "recovering"
            else:
                st = "healthy"
            out.append(_dump({"state": st}))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

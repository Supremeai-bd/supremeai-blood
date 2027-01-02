#!/usr/bin/env python3
"""Reference Python runner for M55 compat_workspace_and_hitl parity suite."""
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


class _FakeRouter:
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
    fa.Query = lambda *a, **kw: None
    fa.Request = object
    sys.modules["fastapi"] = fa
    far = types.ModuleType("fastapi.responses")
    far.JSONResponse = lambda *a, **kw: kw
    far.Response = lambda *a, **kw: kw
    far.StreamingResponse = lambda *a, **kw: {"ok": True}
    sys.modules["fastapi.responses"] = far

    pyd = types.ModuleType("pydantic")
    class _BM:
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
    pyd.BaseModel = _BM
    sys.modules["pydantic"] = pyd

    httpx = types.ModuleType("httpx")
    httpx.HTTPError = Exception
    httpx.AsyncClient = object
    sys.modules["httpx"] = httpx

    # Stubs needed by workspace.py imports
    uss = types.ModuleType("gateway.service.user_store_security")
    sys.modules["gateway.service.user_store_security"] = uss
    aid = types.ModuleType("gateway.service.auth_identity")
    aid.resolve_user_id = lambda *a, **kw: "u1"
    sys.modules["gateway.service.auth_identity"] = aid
    kg = types.ModuleType("gateway.service.keygen")
    kg.generate_key = lambda *a, **kw: ""
    kg.verify_key = lambda *a, **kw: None
    sys.modules["gateway.service.keygen"] = kg
    fcs = types.ModuleType("gateway.service.frontend_compat_speech")
    fcs.fe_transcribe = lambda *a, **kw: None
    fcs.fe_tts_edge = lambda *a, **kw: None
    sys.modules["gateway.service.frontend_compat_speech"] = fcs

    # Wire fake frontend_compat facade BEFORE loading hitl.py (which reads _fc.require_github_admin at import time!)
    fc = types.ModuleType("gateway.service.frontend_compat")
    fc._GH_REPO = "Supremeai-bd/supremeai"
    fc._pending_hitl = {}
    fc._hitl_subscribers = set()
    fc._hitl_sse_tickets = {}
    fc._now = lambda: "2026-12-30T00:00:00Z"
    fc.require_github_admin = lambda: None
    fc._gh = lambda method, path, body=None: (200, [])
    sys.modules["gateway.service.frontend_compat"] = fc

    # Load api_key_contract + seam + workspace + hitl + mcp_gateway
    for name, rel in [
        ("gateway.service.compat.api_key_contract", "service/compat/api_key_contract.py"),
        ("gateway.service.compat.seam", "service/compat/seam.py"),
        ("gateway.service.compat.workspace", "service/compat/workspace.py"),
        ("gateway.service.compat.hitl", "service/compat/hitl.py"),
        ("gateway.service.compat.mcp_gateway", "service/compat/mcp_gateway.py"),
    ]:
        spec = importlib.util.spec_from_file_location(name, str(GW / rel))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return (
        sys.modules["gateway.service.compat.workspace"],
        sys.modules["gateway.service.compat.hitl"],
        sys.modules["gateway.service.compat.mcp_gateway"],
        fc,
    )


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    ws, hitl, mcp_gw, fc = _load_modules()
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "mask_secret":
            out.append(_dump({"masked": ws._mask_api_secret(req.get("raw", ""))}))

        elif op == "validate_api_key":
            try:
                name, rl, scopes = ws._validated_api_key_fields(
                    req.get("body", {}), existing=req.get("existing") or None
                )
                out.append(_dump({
                    "detail": "", "name": name, "ok": True,
                    "rate_limit": rl, "scopes": scopes, "status_code": 200,
                }))
            except _FakeHTTPException as exc:
                out.append(_dump({
                    "detail": exc.detail, "name": "", "ok": False,
                    "rate_limit": 0, "scopes": [], "status_code": exc.status_code,
                }))

        elif op == "api_key_status":
            now_val = float(req.get("now", 1000.0))
            orig_time = ws.time.time
            ws.time.time = lambda: now_val
            try:
                rec = dict(req.get("record", {}))
                rec.pop("secret", None)
                dto = ws._api_key_public_record("u1", rec)
                managed = ws._is_gateway_managed_key(rec)
                out.append(_dump({
                    "has_secret": dto["hasSecret"],
                    "health_status": dto["healthStatus"],
                    "managed": managed,
                    "status": dto["status"],
                }))
            finally:
                ws.time.time = orig_time

        elif op == "browser_origin":
            os.environ["BROWSER_SERVICE_URL"] = req.get("raw", "")
            try:
                orig = ws._browser_service_origin()
                out.append(_dump({"detail": "", "ok": True, "origin": orig, "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "ok": False, "origin": "", "status_code": exc.status_code}))
            finally:
                os.environ.pop("BROWSER_SERVICE_URL", None)

        elif op == "browser_proof":
            env_keys = ("BROWSER_SERVICE_TOKEN", "STEALTH_WEBHOOK_SECRET", "SUPREMEAI_MASTER_KEY", "API_KEY_SIGNING_SECRET")
            for k in env_keys:
                os.environ.pop(k, None)
            if req.get("browser_token"):
                os.environ["BROWSER_SERVICE_TOKEN"] = req["browser_token"]
            if req.get("stealth_secret"):
                os.environ["STEALTH_WEBHOOK_SECRET"] = req["stealth_secret"]
            if req.get("master_key"):
                os.environ["SUPREMEAI_MASTER_KEY"] = req["master_key"]
            if req.get("signing_secret"):
                os.environ["API_KEY_SIGNING_SECRET"] = req["signing_secret"]
            now_val = int(req.get("now", 1000))
            orig_time = ws.time.time
            ws.time.time = lambda: float(now_val)
            try:
                hdrs = ws._browser_owner_proof(req.get("owner", ""))
                out.append(_dump({
                    "detail": "", "ok": True,
                    "owner": hdrs[ws._BROWSER_OWNER_HEADER],
                    "proof": hdrs[ws._BROWSER_PROOF_HEADER],
                    "status_code": 200,
                }))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "ok": False, "owner": "", "proof": "", "status_code": exc.status_code}))
            finally:
                ws.time.time = orig_time
                for k in env_keys:
                    os.environ.pop(k, None)

        elif op == "hitl_reset":
            fc._pending_hitl.clear()
            fc._hitl_sse_tickets.clear()
            out.append(_dump({"ok": True}))

        elif op == "hitl_register":
            payload = hitl.HitlRegisterPayload(
                id=req["id"],
                action_name=req.get("action_name", "act"),
                command=None,
                module=None,
                severity="high",
                context=req.get("context"),
                created_at=None,
                status="pending",
            )
            try:
                res = asyncio.run(hitl.fe_hitl_register(payload))
                out.append(_dump({"detail": "", "ok": True, "record_status": res["record"]["status"], "status_code": 200}))
            except _FakeHTTPException as exc:
                st = fc._pending_hitl.get(req["id"], {}).get("status", "")
                out.append(_dump({"detail": exc.detail, "ok": False, "record_status": st, "status_code": exc.status_code}))

        elif op == "hitl_pending":
            rows = asyncio.run(hitl.fe_hitl_pending())
            out.append(_dump({"ids": [r["id"] for r in rows]}))

        elif op == "hitl_resolve":
            def _fake_gh(method, path, body=None):
                if method == "GET":
                    return int(req.get("gh_get_status", 200)), req.get("gh_get_payload")
                if req.get("gh_raises"):
                    raise RuntimeError("gh boom")
                return int(req.get("gh_post_status", 200)), {"ok": True}

            fc._gh = _fake_gh
            try:
                res = hitl._resolve_hitl(req["id"], req["decision"], req.get("reason", "Rejected by administrator"))
                gh_key = next(iter(res["github"].keys()), "")
                out.append(_dump({
                    "detail": "", "gh_key": gh_key, "message": res["message"],
                    "ok": True, "record_status": res["status"], "status_code": 200,
                }))
            except _FakeHTTPException as exc:
                st = fc._pending_hitl.get(req["id"], {}).get("status", "")
                out.append(_dump({
                    "detail": exc.detail, "gh_key": "", "message": "",
                    "ok": False, "record_status": st, "status_code": exc.status_code,
                }))

        elif op == "hitl_issue_ticket":
            now_val = float(req.get("now", 1000.0))
            orig_time = hitl.time.time
            orig_tok = hitl.secrets.token_urlsafe
            hitl.time.time = lambda: now_val
            hitl.secrets.token_urlsafe = lambda _n: req["ticket"]
            try:
                asyncio.run(hitl.fe_hitl_sse_ticket())
                out.append(_dump({"active_count": len(fc._hitl_sse_tickets)}))
            finally:
                hitl.time.time = orig_time
                hitl.secrets.token_urlsafe = orig_tok

        elif op == "hitl_consume_ticket":
            now_val = float(req.get("now", 1000.0))
            orig_time = hitl.time.time
            hitl.time.time = lambda: now_val
            try:
                asyncio.run(hitl.fe_stream_hitl(ticket=req.get("ticket")))
                out.append(_dump({"ok": True}))
            except _FakeHTTPException:
                out.append(_dump({"ok": False}))
            finally:
                hitl.time.time = orig_time

        elif op == "mcp_claim":
            class _FakeReq:
                def __init__(self, auth, slug):
                    self.headers = {"Authorization": auth} if auth else {}
                    self._slug = slug
                async def json(self):
                    return {"slug": self._slug}
            try:
                res = asyncio.run(mcp_gw.fe_mcp_slug_claim(_FakeReq(req.get("auth_header", ""), req.get("slug", ""))))
                uid = "default_user"
                ah = req.get("auth_header", "")
                if ah.startswith("Bearer "):
                    import hashlib
                    uid = hashlib.sha256(ah.encode()).hexdigest()[:16]
                out.append(_dump({
                    "detail": res["detail"], "gateway_url": res["gateway_url"],
                    "ok": True, "slug": res["slug"], "status_code": 200, "user_id": uid,
                }))
            except _FakeHTTPException as exc:
                out.append(_dump({
                    "detail": exc.detail, "gateway_url": "", "ok": False,
                    "slug": "", "status_code": exc.status_code, "user_id": "",
                }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

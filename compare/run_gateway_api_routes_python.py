#!/usr/bin/env python3
"""Reference Python runner for M58 gateway_api_routes parity suite."""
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
    def __init__(self, *a, **kw):
        pass

    def _dec(self, *a, **kw):
        return lambda fn: fn

    get = post = put = patch = delete = _dec


def _load_modules():
    for pkg in ("gateway", "gateway.service"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    fa = types.ModuleType("fastapi")
    fa.APIRouter = _FakeRouter
    fa.Header = lambda *a, **kw: None
    fa.HTTPException = _FakeHTTPException
    fa.Request = object
    fa.Response = object
    sys.modules["fastapi"] = fa
    far = types.ModuleType("fastapi.responses")
    far.JSONResponse = lambda *a, **kw: kw
    far.HTMLResponse = lambda *a, **kw: a[0] if a else ""
    far.StreamingResponse = lambda *a, **kw: kw
    sys.modules["fastapi.responses"] = far

    pyd = types.ModuleType("pydantic")
    class _BM:
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
    pyd.BaseModel = _BM
    pyd.StrictBool = bool
    sys.modules["pydantic"] = pyd

    # Minimal stubs for route imports
    st_stub = types.ModuleType("gateway.service.storage")
    st_stub.UserStoreUnavailable = RuntimeError
    st_stub.get_user_by_id = lambda _u: None
    sys.modules["gateway.service.storage"] = st_stub
    uss_stub = types.ModuleType("gateway.service.user_store_security")
    sys.modules["gateway.service.user_store_security"] = uss_stub
    arl_stub = types.ModuleType("gateway.service.auth_rate_limit")
    arl_stub.check_login_attempt = lambda *a, **kw: (True, 0.0)
    sys.modules["gateway.service.auth_rate_limit"] = arl_stub

    seam_vals = {
        "_env_admin_emails": lambda: set(),
        "verify_key": lambda _t: None,
        "SUPERADMIN_KEY": "",
        "OPERATOR_KEYS": (),
        "_extract_token": lambda *a: "",
        "_require_operator_key": lambda *a: True,
        "_is_admin_principal": lambda *a: True,
        "squad": None,
    }
    rs_stub = types.ModuleType("gateway.service.route_seam")
    rs_stub.seam = lambda name: seam_vals[name]
    rs_stub.authed_json_object = None
    sys.modules["gateway.service.route_seam"] = rs_stub

    ba_stub = types.ModuleType("gateway.service.brain_adapter")
    sys.modules["gateway.service.brain_adapter"] = ba_stub
    ktp_stub = types.ModuleType("gateway.service.key_type_policy")
    ktp_stub.filter_models_list = lambda _rec, models: models
    sys.modules["gateway.service.key_type_policy"] = ktp_stub

    ar_spec = importlib.util.spec_from_file_location("gateway.service.auth_routes", str(GW / "service" / "auth_routes.py"))
    ar = importlib.util.module_from_spec(ar_spec)
    sys.modules["gateway.service.auth_routes"] = ar
    ar_spec.loader.exec_module(ar)

    # Point L3 path to a temp file so tests never touch repo
    os.environ["GATEWAY_L3_OVERRIDES_PATH"] = "/tmp/m58_l3_overrides_test.json"
    Path("/tmp/m58_l3_overrides_test.json").unlink(missing_ok=True)
    cl_spec = importlib.util.spec_from_file_location("gateway.service.config_layer_routes", str(GW / "service" / "config_layer_routes.py"))
    cl = importlib.util.module_from_spec(cl_spec)
    sys.modules["gateway.service.config_layer_routes"] = cl
    cl_spec.loader.exec_module(cl)

    mr_spec = importlib.util.spec_from_file_location("gateway.service.model_routes", str(GW / "service" / "model_routes.py"))
    mr = importlib.util.module_from_spec(mr_spec)
    sys.modules["gateway.service.model_routes"] = mr
    mr_spec.loader.exec_module(mr)

    return ar, cl, mr, seam_vals, st_stub


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    ar, cl, mr, seam_vals, st_stub = _load_modules()
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "canonical_uid":
            out.append(_dump({"uid": ar._canonical_user_id(req.get("client", ""))}))

        elif op == "register_validate":
            email = str(req.get("email") or req.get("username") or "").strip().lower()
            password = str(req.get("password", ""))
            name = str(req.get("name", "")).strip() or (email.split("@")[0].capitalize() if "@" in email else "User")
            if not email or "@" not in email:
                out.append(_dump({"detail": "Valid email address is required", "email": "", "name": "", "ok": False, "status_code": 400}))
            elif len(password) < 6:
                out.append(_dump({"detail": "Password must be at least 6 characters", "email": "", "name": "", "ok": False, "status_code": 400}))
            else:
                out.append(_dump({"detail": "", "email": email, "name": name, "ok": True, "status_code": 200}))

        elif op == "auth_me":
            seam_vals["verify_key"] = lambda _t: {"client": req.get("client", ""), "quota": req.get("quota", "")}
            seam_vals["_env_admin_emails"] = lambda: set(req.get("admin_emails", []))
            st_stub.get_user_by_id = lambda _u: (
                {"email": req.get("stored_email", ""), "name": req.get("stored_name", "")}
                if (req.get("stored_email") or req.get("stored_name")) else None
            )
            os.environ.pop("SUPREMEAI_ADMIN_LOGIN_EMAIL", None)
            if req.get("admin_login_email"):
                os.environ["SUPREMEAI_ADMIN_LOGIN_EMAIL"] = req["admin_login_email"]
            fake_req = types.SimpleNamespace(headers={"authorization": "Bearer tok"})
            try:
                res = asyncio.run(ar.studio_auth_me(fake_req))
                out.append(_dump({
                    "detail": "", "email": res["email"], "name": res["name"],
                    "ok": True, "role": res["role"], "status_code": 200, "user_id": res["user_id"],
                }))
            except _FakeHTTPException as exc:
                out.append(_dump({
                    "detail": exc.detail, "email": "", "name": "",
                    "ok": False, "role": "", "status_code": exc.status_code, "user_id": "",
                }))
            finally:
                os.environ.pop("SUPREMEAI_ADMIN_LOGIN_EMAIL", None)

        elif op == "logout_valid":
            has_claims = bool(req.get("has_claims"))
            has_exp = bool(req.get("has_exp"))
            cn = str(req.get("client") or "")
            ent = str(req.get("entropy") or "")
            valid = bool(
                has_claims and has_exp and ent
                and (cn in {"admin", "studio-admin", "usr-admin-primary"} or cn.startswith("usr-"))
            )
            out.append(_dump({"valid": valid}))

        elif op == "l3_reset":
            cl._L3_DYNAMIC_OVERRIDES.clear()
            out.append(_dump({"ok": True}))

        elif op == "l3_set":
            fake_req = types.SimpleNamespace(headers={})
            lreq = cl.LayerOverrideRequest(key=req.get("key", ""), value=req.get("value"))
            try:
                res = asyncio.run(cl.update_config_layer(lreq, fake_req, None))
                out.append(_dump({"detail": "", "key": res["key"], "ok": True, "status_code": 200}))
            except _FakeHTTPException as exc:
                out.append(_dump({"detail": exc.detail, "key": "", "ok": False, "status_code": exc.status_code}))

        elif op == "l3_delete":
            fake_req = types.SimpleNamespace(headers={})
            res = asyncio.run(cl.rollback_config_layer(req.get("key", ""), fake_req, None))
            out.append(_dump({"rolled_back": bool(res["rolled_back"])}))

        elif op == "append_msg":
            role = str(req.get("role") or "user")
            content = req.get("content")
            if content is None or not str(content).strip():
                out.append(_dump({"content": "", "detail": "Message content is required", "ok": False, "role": "", "status_code": 400}))
            else:
                out.append(_dump({"content": str(content), "detail": "", "ok": True, "role": role, "status_code": 200}))

        elif op == "superadmin_gates":
            sk = req.get("superadmin_key", "")
            xk = req.get("x_superadmin_key", "")
            api_ok = not (not sk or xk != sk)
            ui_ok = not (sk and xk and xk != sk)
            out.append(_dump({"api_ok": bool(api_ok), "ui_ok": bool(ui_ok)}))

        elif op == "binding_put_key":
            pk = req.get("path_key", "")
            body = {}
            if req.get("has_scope"):
                body["scope"] = req.get("scope", "")
            if req.get("has_label"):
                body["label"] = req.get("label", "")
            body.setdefault("scope", pk.split(":", 1)[0] if ":" in pk else "provider")
            body.setdefault("label", pk.split(":", 1)[1] if ":" in pk else "")
            computed = f"{body['scope']}:{body['label']}"
            if computed != pk:
                out.append(_dump({
                    "detail": f"binding_key mismatch: path '{pk}' vs payload '{computed}'",
                    "label": body["label"], "ok": False, "scope": body["scope"], "status_code": 400,
                }))
            else:
                out.append(_dump({"detail": "", "label": body["label"], "ok": True, "scope": body["scope"], "status_code": 200}))

        elif op == "slot_cooldown":
            rem = max(0, int(float(req.get("cooldown_until", 0.0)) - float(req.get("now", 0.0))))
            out.append(_dump({"remaining_s": rem}))

        elif op == "virtual_models":
            ht = int(req.get("healthy_total", 0))
            seam_vals["squad"] = types.SimpleNamespace(stats=lambda: {"total_healthy_keys": ht})
            res = asyncio.run(mr.list_models(types.SimpleNamespace(state=None)))
            out.append(_dump({"models": [{"healthy_keys": m["healthy_keys"], "id": m["id"]} for m in res["data"]]}))

        elif op == "stream_alias":
            rb = req.get("body")
            if not isinstance(rb, dict):
                out.append(_dump({"detail": "Invalid request body", "first_content": "", "model": "", "msg_count": 0, "ok": False, "status_code": 400, "stream": False}))
            else:
                msgs = rb.get("messages")
                first_c = ""
                if not msgs and "message" in rb:
                    first_c = str(rb["message"])
                    msgs = [{"role": "user", "content": first_c}]
                elif not msgs:
                    msgs = []
                b = dict(rb)
                b["messages"] = msgs
                b["stream"] = True
                b.setdefault("model", "auto")
                out.append(_dump({
                    "detail": "", "first_content": first_c, "model": str(b["model"]),
                    "msg_count": len(msgs), "ok": True, "status_code": 200, "stream": True,
                }))

        elif op == "pm_consent":
            valid = not (bool(req.get("enabled")) and req.get("policy_version") != "personal-memory-v1")
            out.append(_dump({"valid": valid}))

        elif op == "redact_telemetry":
            kept = [k for k in req.get("keys", []) if k not in ("providers", "keys", "key_details", "per_provider")]
            out.append(_dump({"keys": kept}))

        elif op == "sse_pref_gate":
            authed = bool(req.get("authed"))
            cid = req.get("caller_id", "")
            puid = req.get("path_user_id", "")
            act = int(req.get("active_count", 0))
            m = int(req.get("max_per_user", 3))
            if not authed:
                out.append(_dump({"detail": "Unauthorized: valid X-SupremeAI-Key / Bearer token required", "ok": False, "status_code": 401}))
            elif cid == "anonymous" or cid != puid:
                out.append(_dump({"detail": "Forbidden: cannot stream another user's preferences", "ok": False, "status_code": 403}))
            elif act >= m:
                out.append(_dump({"detail": f"Too many SSE connections for user (max {m})", "ok": False, "status_code": 429}))
            else:
                out.append(_dump({"detail": "", "ok": True, "status_code": 200}))

        elif op == "patch_conv_validate":
            if not req.get("storage_ready", True):
                out.append(_dump({"detail": "Conversation storage unavailable", "ok": False, "status_code": 503}))
            elif not req.get("has_title", False) and not req.get("has_metadata", False):
                out.append(_dump({"detail": "At least one of title or metadata must be provided", "ok": False, "status_code": 422}))
            else:
                out.append(_dump({"detail": "", "ok": True, "status_code": 200}))

        elif op == "turnstile_gate":
            en = str(req.get("enforce_env", "")).strip().lower()
            sec = str(req.get("secret_env", "")).strip()
            tok = str(req.get("token", "")).strip()
            if en not in ("1", "true", "yes") or not sec:
                out.append(_dump({"detail": "", "ok": True, "status_code": 200}))
            elif not tok:
                out.append(_dump({"detail": "Captcha verification required", "ok": False, "status_code": 403}))
            elif req.get("transport_error", False):
                out.append(_dump({"detail": "Captcha verification temporarily unavailable", "ok": False, "status_code": 503}))
            elif not req.get("success", False):
                out.append(_dump({"detail": "Captcha verification failed", "ok": False, "status_code": 403}))
            else:
                out.append(_dump({"detail": "", "ok": True, "status_code": 200}))

        elif op == "agent_stream":
            if not req.get("has_base"):
                out.append(_dump({"detail": "agent stream unavailable: CORE_API_URL is not configured", "ok": False, "status_code": 503}))
            elif req.get("http_error_name"):
                out.append(_dump({"detail": f"core API unreachable for agent stream ({req['http_error_name']})", "ok": False, "status_code": 503}))
            elif int(req.get("status_code", 200)) >= 500:
                out.append(_dump({"detail": "core API failed while streaming the agent turn", "ok": False, "status_code": 502}))
            elif int(req.get("status_code", 200)) >= 400:
                out.append(_dump({"detail": req.get("err_detail", ""), "ok": False, "status_code": int(req["status_code"])}))
            else:
                out.append(_dump({"detail": "", "ok": True, "status_code": 200}))
        else:
            raise ValueError(f"unknown op: {op}")

    Path("/tmp/m58_l3_overrides_test.json").unlink(missing_ok=True)
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

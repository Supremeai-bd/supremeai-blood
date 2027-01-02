#!/usr/bin/env python3
"""Reference Python runner for Phase 3.2b `core_security_guards_and_limits` parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg"


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def critical(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail: str = ""):
        self.status_code = status_code
        self.detail = detail


def _load():
    for pkg in ("core", "core.monitoring", "core.messaging", "core.cache", "core.errors", "core.security"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    cfg = types.ModuleType("core.config")
    cfg.settings = types.SimpleNamespace(sandbox_root="/tmp/sandboxes", env="production")
    sys.modules["core.config"] = cfg

    eb = types.ModuleType("core.messaging.event_bus")
    eb.ErrorContext = lambda **kw: kw
    eb.ErrorEvent = lambda **kw: kw
    eb.error_event_bus = types.SimpleNamespace(emit=lambda _e: None)
    sys.modules["core.messaging.event_bus"] = eb

    err_bus = types.ModuleType("core.errors.error_bus")
    err_bus.with_error_bus = lambda _name: (lambda fn: fn)
    sys.modules["core.errors.error_bus"] = err_bus

    rm = types.ModuleType("core.cache.redis_manager")
    class _NoRedis:
        client = None
        async def get_client_async(self):
            return None
    rm.redis_manager = _NoRedis()
    sys.modules["core.cache.redis_manager"] = rm

    fa = types.ModuleType("fastapi")
    fa.HTTPException = _FakeHTTPException
    fa.Request = object
    fa.WebSocket = object
    fa.status = types.SimpleNamespace(WS_1008_POLICY_VIOLATION=1008)
    fa_resp = types.ModuleType("fastapi.responses")
    fa_resp.JSONResponse = lambda **kw: kw
    fa_ws = types.ModuleType("fastapi.websockets")
    class _WSD(Exception):
        pass
    fa_ws.WebSocketDisconnect = _WSD
    sys.modules["fastapi"] = fa
    sys.modules["fastapi.responses"] = fa_resp
    sys.modules["fastapi.websockets"] = fa_ws

    st_mw = types.ModuleType("starlette.middleware.base")
    class _Base:
        def __init__(self, app):
            self.app = app
    st_mw.BaseHTTPMiddleware = _Base
    sys.modules["starlette"] = types.ModuleType("starlette")
    sys.modules["starlette.middleware"] = types.ModuleType("starlette.middleware")
    sys.modules["starlette.middleware.base"] = st_mw

    ws_state = {"verify_ok": True, "role": "user"}
    def _verify_token(_tok):
        if not ws_state["verify_ok"]:
            raise ValueError("bad token")
        return {"role": ws_state["role"]}
    sys.modules["core.security"].verify_token = _verify_token

    sc = types.ModuleType("core.service_container")
    sc.redis_queue = None
    sys.modules["core.service_container"] = sc
    sys.modules["core"].service_container = sc

    def _imp(name: str, path: Path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    cg = _imp("core.security.codegen_gate", CP / "security" / "codegen_gate.py")
    rg = _imp("core.security.resource_guard", CP / "security" / "resource_guard.py")
    wa = _imp("core.security.workload_admission", CP / "security" / "workload_admission.py")
    gp = _imp("core.security.governance_policy", CP / "security" / "governance_policy.py")
    ak = _imp("core.security.api_key_limiter", CP / "security" / "api_key_limiter.py")
    rl = _imp("core.security.rate_limiter", CP / "security" / "rate_limiter.py")
    ipb = _imp("core.security.ip_blocklist_manager", CP / "security" / "ip_blocklist_manager.py")
    wsa = _imp("core.security.ws_auth", CP / "security" / "ws_auth.py")
    return cg, rg, wa, gp, ak, rl, ipb, wsa, cfg.settings, sc, ws_state


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    cg, rg, wa, gp, ak, rl, ipb, wsa, settings, sc, ws_state = _load()
    gov = gp.GovernancePolicy()
    wac = wa.WorkloadAdmissionController()
    rl_inst = rl.SlidingWindowRateLimiter()
    ip_mgr = ipb.IPBlocklistManager()
    ip_store: dict[str, str] = {}

    class _FakeRQ:
        def __init__(self, configured: bool, down: bool):
            self.configured = configured
            self._down = down
        def get(self, k):
            if self._down:
                raise RuntimeError("redis down")
            return ip_store.get(k)
        def set(self, k, v, ex=None):
            if self._down:
                raise RuntimeError("redis down")
            ip_store[k] = v

    sc.redis_queue = _FakeRQ(True, False)

    out = []
    for raw in sys.stdin.read().splitlines():
        if not raw.strip():
            continue
        req = json.loads(raw)
        op = req["op"]

        if op == "codegen_gate":
            s_env, s_h = os.environ.get("ENV"), os.environ.get(cg.ALLOW_INPROCESS_CODEGEN_ENV)
            try:
                os.environ["ENV"] = req.get("env", "")
                os.environ[cg.ALLOW_INPROCESS_CODEGEN_ENV] = req.get("hatch", "")
                out.append(_dump({
                    "enabled": bool(cg.inprocess_codegen_enabled()),
                    "reason": cg.denied_reason(req.get("context", "tool_forge")),
                }))
            finally:
                if s_env is None: os.environ.pop("ENV", None)
                else: os.environ["ENV"] = s_env
                if s_h is None: os.environ.pop(cg.ALLOW_INPROCESS_CODEGEN_ENV, None)
                else: os.environ[cg.ALLOW_INPROCESS_CODEGEN_ENV] = s_h

        elif op == "resource_guard":
            roots = [Path(r).resolve() for r in (req.get("roots") or ["/app/supremeai_2.0", "/mnt/data"])]
            rg.ResourceGuard.PROJECT_ROOT = roots[0]
            rg.ResourceGuard.PERSISTENT_DATA_DIR = roots[1] if len(roots) > 1 else roots[0]
            rg.ResourceGuard.SANDBOX_ROOT = roots[2] if len(roots) > 2 else roots[0]
            saved_gw = os.environ.get("GITHUB_WORKSPACE")
            os.environ["GITHUB_WORKSPACE"] = str(roots[3] if len(roots) > 3 else roots[0])
            try:
                res = rg.ResourceGuard.verify_path(req.get("path", ""))
                out.append(_dump({"error": "", "ok": True, "resolved": str(res)}))
            except (PermissionError, ValueError) as exc:
                out.append(_dump({"error": str(exc), "ok": False, "resolved": ""}))
            finally:
                if saved_gw is None: os.environ.pop("GITHUB_WORKSPACE", None)
                else: os.environ["GITHUB_WORKSPACE"] = saved_gw

        elif op == "workload_admit":
            wa.MAX_AGENTS_PER_USER = int(req.get("max_agents", 5))
            wa.MAX_PARALLELISM = int(req.get("max_parallelism", 10))
            wa.MAX_PROMPT_TOKENS = int(req.get("max_prompt_tokens", 32000))
            wa.MAX_RETRIES = int(req.get("max_retries", 3))
            wa.MAX_QUEUE_DEPTH = int(req.get("max_queue_depth", 50))
            r = wac.admit(wa.AdmissionRequest(
                user_id=req.get("user_id", "u1"),
                agent_count=int(req.get("agent_count", 1)),
                parallelism=int(req.get("parallelism", 1)),
                prompt_text=req.get("prompt_text", ""),
                retry_count=int(req.get("retry_count", 0)),
                queue_depth=int(req.get("queue_depth", 0)),
            ))
            out.append(_dump({
                "http_status": int(r.http_status),
                "reason": r.reason,
                "verdict": str(r.verdict),
            }))

        elif op == "governance_target":
            p = req.get("path", "")
            norm = gp.normalize_module_path(p)
            allowed, reason = gov.validate_evolution_target(p)
            out.append(_dump({"allowed": bool(allowed), "normalized": norm, "reason": reason}))

        elif op == "extract_api_key":
            hdrs = {}
            if req.get("x_api_key") is not None:
                hdrs["x-api-key"] = req["x_api_key"]
            if req.get("authorization") is not None:
                hdrs["authorization"] = req["authorization"]
            fake_req = types.SimpleNamespace(headers=hdrs)
            out.append(_dump({"key": ak.APIKeyLimiterMiddleware._extract_api_key(fake_req)}))

        elif op == "ak_reset":
            ak._FALLBACK_HITS.clear()
            out.append('{"ok":true}')

        elif op == "ak_allow":
            now = float(req.get("now", 1000.0))
            orig_time = ak.time.time
            ak.time.time = lambda: now
            try:
                h = req.get("hash", "")
                ok = ak._fallback_allow(h, int(req.get("max_requests", 60)))
                cnt = len(ak._FALLBACK_HITS.get(h[:16], []))
            finally:
                ak.time.time = orig_time
            out.append(_dump({"allowed": bool(ok), "count": cnt}))

        elif op == "rate_limiter_unavailable":
            settings.env = req.get("env", "production")
            allowed, cur, rem = asyncio.run(rl_inst.is_allowed("1.2.3.4", int(req.get("limit", 10)), 60))
            out.append(_dump({"allowed": bool(allowed), "current": int(cur), "remaining": int(rem)}))

        elif op == "ip_reset":
            ip_store.clear()
            sc.redis_queue = _FakeRQ(bool(req.get("configured", True)), bool(req.get("redis_down", False)))
            out.append('{"ok":true}')

        elif op == "ip_block":
            ip = req.get("ip", "")
            ok = ip_mgr.block_ip(ip, reason=req.get("reason", "suspicious_activity"))
            blk = ip_mgr.is_ip_blocked(ip)
            out.append(_dump({"blocked": bool(blk), "ok": bool(ok)}))

        elif op == "ip_release":
            ip = req.get("ip", "")
            ok = ip_mgr.release_ip(ip)
            blk = ip_mgr.is_ip_blocked(ip)
            out.append(_dump({"blocked": bool(blk), "ok": bool(ok)}))

        elif op == "ws_auth":
            ws_state["verify_ok"] = bool(req.get("verify_ok", True))
            ws_state["role"] = req.get("verified_role", "user")
            closed = {"code": 0, "reason": ""}
            msg = {"type": req.get("msg_type", ""), "token": req.get("msg_token")} if req.get("msg_is_dict", True) else ["not-a-dict"]
            cookies = {}
            if req.get("cookie_token") is not None:
                cookies["supreme_access_token"] = req["cookie_token"]
            class _FakeWS:
                def __init__(self):
                    self.cookies = cookies
                async def receive_json(self):
                    return msg
                async def close(self, code=1008, reason=""):
                    closed["code"] = code
                    closed["reason"] = reason
            payload = asyncio.run(wsa.authenticate_websocket(
                _FakeWS(),
                token=req.get("query_token"),
                require_admin=bool(req.get("require_admin", False)),
            ))
            out.append(_dump({
                "close_code": closed["code"],
                "close_reason": closed["reason"],
                "ok": payload is not None,
                "role": payload.get("role", "") if payload else "",
            }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

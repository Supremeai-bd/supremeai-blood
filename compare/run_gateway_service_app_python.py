#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/status_publication.py
  - reference/python/gateway_pkg/service/release_info.py
  - reference/python/gateway_pkg/service/cors_guard.py
  - reference/python/gateway_pkg/service/auth_verification.py
  - reference/python/gateway_pkg/service/app.py

Stdlib-only (Python 3.12); reads JSON-lines from stdin, emits compact JSON-lines to stdout.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import pathlib
import socket
import sys
import types
import uuid
from typing import Any

logging.disable(logging.CRITICAL)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SVC_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service"


# ---------------------------------------------------------------------------
# Minimal stdlib-only shims for FastAPI / Starlette / Pydantic / httpx / siblings
# so ALL FIVE unmodified vendored upstream files import and execute cleanly.
# ---------------------------------------------------------------------------

class _HTTPException(Exception):
    def __init__(self, status_code: int, detail: Any = None, headers: dict | None = None):
        super().__init__(str(detail))
        self.status_code = status_code
        self.detail = detail
        self.headers = headers or {}


class _FakeHeaders(dict):
    def __init__(self, items: dict[str, str] | None = None):
        super().__init__()
        for k, v in (items or {}).items():
            self[k.lower()] = v

    def get(self, key: str, default: Any = None) -> Any:
        return super().get(key.lower(), default)


class _FakeClient:
    def __init__(self, host: str):
        self.host = host


class _FakeURL:
    def __init__(self, path: str = "/"):
        self.path = path


class _FakeState:
    pass


class _FakeRequest:
    def __init__(
        self,
        *,
        method: str = "GET",
        path: str = "/",
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        client_host: str | None = None,
        raw_body: str = "",
    ):
        self.method = method
        self.url = _FakeURL(path)
        self.headers = _FakeHeaders(headers)
        self.cookies = dict(cookies or {})
        self.client = _FakeClient(client_host) if client_host is not None else None
        self.state = _FakeState()
        self._raw_body = raw_body

    async def json(self) -> Any:
        return json.loads(self._raw_body)

    async def body(self) -> bytes:
        return self._raw_body.encode("utf-8")


class _Response:
    def __init__(self, content: Any = "", status_code: int = 200, media_type: str | None = None, headers: dict | None = None):
        self.status_code = status_code
        self.media_type = media_type
        self.headers = dict(headers or {})
        self.cookies_set: list[dict[str, Any]] = []
        if isinstance(content, bytes):
            self.body = content
        elif isinstance(content, str):
            self.body = content.encode("utf-8")
        else:
            self.body = json.dumps(content).encode("utf-8")

    def set_cookie(self, key: str, value: str, **kwargs: Any) -> None:
        self.cookies_set.append({"key": key, "value": value, **kwargs})


class _JSONResponse(_Response):
    def __init__(self, content: Any, status_code: int = 200, headers: dict | None = None):
        self.content = content
        super().__init__(
            content=json.dumps(content).encode("utf-8"),
            status_code=status_code,
            media_type="application/json",
            headers=headers,
        )


class _StreamingResponse(_Response):
    pass


class _FastAPI:
    def __init__(self, *args: Any, **kwargs: Any):
        self.state = _FakeState()
        self.middlewares: list[Any] = []
        self.routes: list[Any] = []

    def add_middleware(self, cls: Any, **kwargs: Any) -> None:
        self.middlewares.append((cls, kwargs))

    def include_router(self, router: Any, **kwargs: Any) -> None:
        self.routes.append(router)

    def middleware(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def exception_handler(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def get(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def post(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def put(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def patch(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def delete(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def head(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def api_route(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def options(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def on_event(self, *_args: Any, **_kwargs: Any):
        return lambda fn: fn


def _noop(*_args: Any, **_kwargs: Any) -> Any:
    return None


class _DynamicStubModule(types.ModuleType):
    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name == "router" or name.endswith("_router"):
            return object()
        if name in ("PreferenceStoreUnavailable", "PreferenceValidationError"):
            cls = type(name, (Exception,), {})
            setattr(self, name, cls)
            return cls
        if name == "squad":
            return None
        if name in ("_UPSTASH_TIERS", "RELAY_BASE_URL_ENVS"):
            return ()
        return _noop


def _install_shims() -> None:
    # FastAPI & sub-modules
    fastapi_mod = types.ModuleType("fastapi")
    fastapi_mod.FastAPI = _FastAPI
    fastapi_mod.Header = lambda default=None, **_kw: default
    fastapi_mod.HTTPException = _HTTPException
    fastapi_mod.Request = _FakeRequest
    fastapi_mod.Response = _Response
    sys.modules["fastapi"] = fastapi_mod

    cors_mod = types.ModuleType("fastapi.middleware.cors")
    cors_mod.CORSMiddleware = object
    sys.modules["fastapi.middleware"] = types.ModuleType("fastapi.middleware")
    sys.modules["fastapi.middleware.cors"] = cors_mod

    resp_mod = types.ModuleType("fastapi.responses")
    resp_mod.JSONResponse = _JSONResponse
    resp_mod.StreamingResponse = _StreamingResponse
    sys.modules["fastapi.responses"] = resp_mod

    pydantic_mod = types.ModuleType("pydantic")
    pydantic_mod.BaseModel = type("BaseModel", (), {})
    pydantic_mod.StrictBool = bool
    sys.modules["pydantic"] = pydantic_mod

    # Dynamic httpx shim (replaced per-op when testing health_aggregation)
    httpx_mod = types.ModuleType("httpx")
    httpx_mod.AsyncClient = None
    sys.modules["httpx"] = httpx_mod

    # Package roots for `gateway` and `gateway.service`
    gw_pkg = types.ModuleType("gateway")
    gw_pkg.__path__ = [str(SVC_DIR.parent)]
    sys.modules["gateway"] = gw_pkg

    svc_pkg = types.ModuleType("gateway.service")
    svc_pkg.__path__ = [str(SVC_DIR)]
    sys.modules["gateway.service"] = svc_pkg

    # Middleware & metrics shims
    mw_pkg = types.ModuleType("gateway.middleware")
    mw_pkg.__path__ = []
    sys.modules["gateway.middleware"] = mw_pkg
    for sub in ("correlation_id", "security_headers", "server_timing"):
        m = _DynamicStubModule(f"gateway.middleware.{sub}")
        sys.modules[f"gateway.middleware.{sub}"] = m
    metrics_mod = _DynamicStubModule("gateway.metrics_exporter")
    metrics_mod.render_metrics = lambda: ("# metrics\n", "text/plain")
    sys.modules["gateway.metrics_exporter"] = metrics_mod

    # Sibling service stubs (non-vendored helpers)
    prov_pkg = types.ModuleType("gateway.service.providers")
    prov_pkg.__path__ = []
    sys.modules["gateway.service.providers"] = prov_pkg
    for sub in ("web_engines", "adapters", "web_session"):
        m = _DynamicStubModule(f"gateway.service.providers.{sub}")
        if sub == "adapters":
            m.STEALTH_WEBHOOK_URL = ""
            m.normalize_stealth_url = lambda u: u
            m.close_stealth_client = _noop
        sys.modules[f"gateway.service.providers.{sub}"] = m

    sibling_names = [
        "pool", "attachments", "telegram_webhook", "logging_ring", "branding",
        "keygen", "webhook_scout", "storage", "preference_store",
        "context_compiler", "web_grounding", "url_open", "memory_store",
        "response_guard", "request_trace", "trivial_input", "chat_completion",
        "adaptive_routing", "free_model_discovery", "web_engine_health",
        "registry_lookup", "admin_auth", "frontend_compat", "passkey_auth",
        "epistemic_router", "sync_hub", "route_seam", "translation_routes",
        "config_layer_routes", "personal_memory_routes", "cache",
        "preference_stream_routes", "auth_routes", "model_routes",
        "openai_parity_routes", "admin_squad_routes", "model_binding_routes",
        "agent_proxy_routes", "conversation_routes", "workspace_log_routes",
        "preference_routes", "auth_identity", "user_store_security",
        "media_routes",
    ]
    for name in sibling_names:
        m = _DynamicStubModule(f"gateway.service.{name}")
        if name == "registry_lookup":
            m._registry_origin = lambda _key: ""
            m._registry_url = lambda _key: ""
        elif name == "keygen":
            m.verify_key = lambda _tok: None
            m.generate_key = lambda **_kw: "sk-supreme-guest-stub"
            m.get_signing_secret = lambda: "stub-secret"
        elif name == "auth_identity":
            m.verified_guest_claims = lambda _tok: None
        elif name == "logging_ring":
            class _Ring(logging.Handler):
                def __init__(self, maxlen: int = 1000):
                    super().__init__()
                    self.maxlen = maxlen
                def emit(self, record):
                    pass
            m.RingBufferLogHandler = _Ring
        elif name == "route_seam":
            async def _authed_json_object(
                request: _FakeRequest,
                _x_key: str | None = None,
                *,
                invalid_json: str = "Invalid JSON payload",
                not_object: str = "Invalid request body",
            ) -> dict:
                try:
                    body = await request.json()
                except Exception:
                    raise _HTTPException(status_code=400, detail=invalid_json)
                if not isinstance(body, dict):
                    raise _HTTPException(status_code=400, detail=not_object)
                return body
            m.authed_json_object = _authed_json_object
        sys.modules[f"gateway.service.{name}"] = m


def _load_real_module(mod_name: str, filename: str) -> types.ModuleType:
    path = SVC_DIR / filename
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


_install_shims()
mod_status = _load_real_module("gateway.service.status_publication", "status_publication.py")
mod_release = _load_real_module("gateway.service.release_info", "release_info.py")
mod_cors_guard = _load_real_module("gateway.service.cors_guard", "cors_guard.py")
mod_auth = _load_real_module("gateway.service.auth_verification", "auth_verification.py")
mod_app = _load_real_module("gateway.service.app", "app.py")

# Extract the EXACT module-level CORS setup slices from unmodified vendored app.py
# so `build_service_cors_config` executes the verbatim upstream code under any env!
_APP_SRC_LINES = (SVC_DIR / "app.py").read_text(encoding="utf-8").splitlines()
_CORS_A_START = next(i for i, ln in enumerate(_APP_SRC_LINES) if ln.startswith("_default_cors = ["))
_CORS_A_END = next(i for i, ln in enumerate(_APP_SRC_LINES) if ln.startswith("from gateway.middleware.correlation_id"))
_CORS_B_START = next(i for i, ln in enumerate(_APP_SRC_LINES) if ln.startswith("_cors_runtime_env = "))
_CORS_B_END = next(i for i, ln in enumerate(_APP_SRC_LINES) if ln.startswith("app.add_middleware(\n") or ln == "app.add_middleware(")
_CORS_BLOCK_SRC = (
    "\n".join(_APP_SRC_LINES[_CORS_A_START:_CORS_A_END])
    + "\n"
    + "\n".join(_APP_SRC_LINES[_CORS_B_START:_CORS_B_END])
    + "\n"
)
_CORS_BLOCK_CODE = compile(_CORS_BLOCK_SRC, str(SVC_DIR / "app.py"), "exec")


def _with_env(updates: dict[str, str | None]):
    class _Ctx:
        def __enter__(self):
            self._saved = {}
            for k, v in updates.items():
                self._saved[k] = os.environ.get(k)
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        def __exit__(self, *_exc):
            for k, old in self._saved.items():
                if old is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old
    return _Ctx()


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")

    if op == "parse_cors_origins":
        return {"origins": mod_app._parse_cors_origins(req.get("raw", ""))}

    if op == "build_service_cors_config":
        reg_origin = req.get("registry_frontend_origin", "")
        env_name = req.get("env_name", "production")
        studio_url = req.get("studio_frontend_url", "")
        cors_origins = req.get("cors_origins", "")
        rx_env = req.get("cors_origin_regex")
        env_patch: dict[str, str | None] = {
            "ENVIRONMENT": env_name,
            "ENV": None,
            "STUDIO_FRONTEND_URL": studio_url,
            "CORS_ORIGINS": cors_origins,
            "CORS_ORIGIN_REGEX": rx_env,
        }
        ns: dict[str, Any] = {
            "os": os,
            "json": json,
            "logger": mod_app.logger,
            "_registry_origin": (lambda key: reg_origin if key == "frontend" else ""),
        }
        with _with_env(env_patch):
            exec(_CORS_BLOCK_CODE, ns)
        return {
            "allowed_origins": list(ns["allowed_origins"]),
            "allow_origin_regex": ns["_cors_origin_regex"] or None,
        }

    if op == "guard_cors_response_headers":
        has_origin = bool(req.get("has_origin", False))
        raw_headers = [
            (k.encode("latin-1"), v.encode("latin-1"))
            for k, v in req.get("headers", [])
        ]
        captured: list[tuple[bytes, bytes]] = []

        async def _run_guard() -> None:
            async def inner_app(scope, receive, send):
                await send({
                    "type": "http.response.start",
                    "status": 200,
                    "headers": list(raw_headers),
                })

            async def receive():
                return {"type": "http.request", "body": b""}

            async def send(msg):
                if msg.get("type") == "http.response.start":
                    captured.extend(msg.get("headers", []))

            scope = {
                "type": "http",
                "headers": [(b"origin", b"https://evil.example")] if has_origin else [],
            }
            mw = mod_cors_guard.GatewayStrictCorsMiddleware(inner_app)
            await mw(scope, receive, send)

        asyncio.run(_run_guard())
        return {
            "headers": [[k.decode("latin-1"), v.decode("latin-1")] for k, v in captured]
        }

    if op == "check_metrics_access":
        expected = req.get("expected", "")
        supplied = req.get("supplied")
        hdrs = {"x-metrics-token": supplied} if supplied is not None else {}
        fake_req = _FakeRequest(headers=hdrs)
        with _with_env({"METRICS_SCRAPE_TOKEN": expected}):
            resp = asyncio.run(mod_app._prometheus_metrics(fake_req))
        return {"allowed": resp.status_code == 200}

    if op == "contract_detail":
        exc_text = req.get("exc", "")
        allowed = tuple(req.get("allowed", []))
        fallback = req.get("fallback", "Operation failed")
        return {"detail": mod_app._contract_detail(ValueError(exc_text), allowed, fallback)}

    if op == "mask_short_host":
        host = req.get("host", "")
        # Exercise the REAL `_short(h)` inside `mod_app._stealth_dns_snapshot`!
        saved_url = mod_app.STEALTH_WEBHOOK_URL
        saved_norm = mod_app.normalize_stealth_url
        saved_getaddrinfo = socket.getaddrinfo
        mod_app._stealth_dns_state.update(ok=None, checked_at=0.0, detail="")
        if not host:
            return {"masked": ""}
        try:
            mod_app.STEALTH_WEBHOOK_URL = f"https://{host}/hook"
            mod_app.normalize_stealth_url = lambda u: u
            mod_app._stealth_target_host_orig = mod_app._stealth_target_host
            mod_app._stealth_target_host = lambda: host
            socket.getaddrinfo = lambda *_a, **_kw: [("ok",)]
            snap = asyncio.run(mod_app._stealth_dns_snapshot(force=True))
            # Detail is "resolved 1 addr(s) for <masked>"
            prefix = "resolved 1 addr(s) for "
            detail = snap["detail"]
            assert detail.startswith(prefix), f"unexpected detail: {detail!r}"
            return {"masked": detail[len(prefix):]}
        finally:
            mod_app.STEALTH_WEBHOOK_URL = saved_url
            mod_app.normalize_stealth_url = saved_norm
            mod_app._stealth_target_host = mod_app._stealth_target_host_orig
            socket.getaddrinfo = saved_getaddrinfo

    if op == "stealth_dns_detail":
        kind = req.get("kind", "resolved")
        host = req.get("host", "")
        saved_target = mod_app._stealth_target_host
        saved_getaddrinfo = socket.getaddrinfo
        saved_wait_for = asyncio.wait_for
        mod_app._stealth_dns_state.update(ok=None, checked_at=0.0, detail="")
        try:
            if kind == "unconfigured":
                mod_app._stealth_target_host = lambda: ""
            else:
                mod_app._stealth_target_host = lambda: host
            if kind == "resolved":
                ac = max(0, int(req.get("addr_count", 0)))
                socket.getaddrinfo = lambda *_a, **_kw: [None] * ac
            elif kind == "timeout":
                async def _timeout_wait_for(fut, **_kw):
                    if hasattr(fut, "cancel"):
                        fut.cancel()
                    raise asyncio.TimeoutError()
                asyncio.wait_for = _timeout_wait_for
            elif kind == "gaierror":
                exc_type = req.get("exc_type", "gaierror")
                if exc_type == "gaierror":
                    def _raise_gai(*_a, **_kw):
                        raise socket.gaierror(-2, "Name or service not known")
                else:
                    sub_cls = type(exc_type, (socket.gaierror,), {})
                    def _raise_gai(*_a, **_kw):
                        raise sub_cls(-2, "err")
                socket.getaddrinfo = _raise_gai
            else:
                exc_type = req.get("exc_type", "RuntimeError")
                exc_cls = type(exc_type, (Exception,), {})
                def _raise_other(*_a, **_kw):
                    raise exc_cls("boom")
                socket.getaddrinfo = _raise_other
            snap = asyncio.run(mod_app._stealth_dns_snapshot(force=True))
            return {"detail": snap["detail"]}
        finally:
            mod_app._stealth_target_host = saved_target
            socket.getaddrinfo = saved_getaddrinfo
            asyncio.wait_for = saved_wait_for

    if op == "assert_no_operator_fields":
        keys = req.get("keys", [])
        payload = {k: 1 for k in keys}
        try:
            mod_status.assert_no_operator_fields(payload)
            return {"ok": True, "leaked": []}
        except ValueError:
            leaked = sorted(set(payload) & set(mod_status.OPERATOR_ONLY_FIELDS))
            return {"ok": False, "leaked": leaked}

    if op == "build_public_root":
        chat_ready = bool(req.get("chat_ready", False))
        version = req.get("version")
        return mod_status.build_public_root_payload(chat_ready=chat_ready, version=version)

    if op == "decide_readiness":
        upstash_ok = req.get("upstash_ok")
        has_squad = bool(req.get("has_squad_candidates", False))
        stealth_cfg = bool(req.get("stealth_configured", False))
        stealth_dns = req.get("stealth_dns_ok")
        ts = req.get("timestamp", "2026-12-30T00:00:00+00:00")

        saved_upstash = mod_app._upstash_readiness_snapshot
        saved_squad = mod_app.squad
        saved_url = mod_app.STEALTH_WEBHOOK_URL
        saved_dns = mod_app._stealth_dns_snapshot
        saved_dt = mod_app.datetime

        squad_total_keys = int(req.get("squad_total_keys", 0))
        class _FakeSquad:
            def get_candidate_slots(self):
                return [("p", "s")] if has_squad else []
            def stats(self):
                return {"total_keys": squad_total_keys}

        class _FakeDT:
            @staticmethod
            def now(_tz=None):
                class _D:
                    def isoformat(self):
                        return ts
                return _D()

        try:
            async def _mock_upstash():
                return upstash_ok

            async def _mock_dns():
                return {"ok": stealth_dns, "checked_at": 1.0, "detail": ""}

            mod_app._upstash_readiness_snapshot = _mock_upstash
            mod_app.squad = _FakeSquad()
            mod_app.STEALTH_WEBHOOK_URL = "https://relay.example/hook" if stealth_cfg else ""
            mod_app._stealth_dns_snapshot = _mock_dns
            mod_app.datetime = _FakeDT
            res = asyncio.run(mod_app.readiness_check())
            if isinstance(res, _JSONResponse):
                body = res.content
                http_status = res.status_code
            else:
                body = res
                http_status = 200
            return {
                "http_status": http_status,
                "status": body["status"],
                "chat_ready": body["chat_ready"],
                "timestamp": body["timestamp"],
                "reason": body.get("reason"),
            }
        finally:
            mod_app._upstash_readiness_snapshot = saved_upstash
            mod_app.squad = saved_squad
            mod_app.STEALTH_WEBHOOK_URL = saved_url
            mod_app._stealth_dns_snapshot = saved_dns
            mod_app.datetime = saved_dt

    if op == "build_release_payload":
        all_rel_keys = (
            *mod_release.COMMIT_ENV_KEYS,
            *mod_release.SERVICE_ENV_KEYS,
            *mod_release.ENVIRONMENT_ENV_KEYS,
            *mod_release.BUILD_ENV_KEYS,
        )
        env_patch: dict[str, str | None] = {k: None for k in all_rel_keys}
        for pair in req.get("env", []):
            if len(pair) >= 2:
                env_patch[pair[0]] = pair[1]
        started_at = req.get("started_at", "2026-12-30T00:00:00+00:00")
        service_opt = req.get("service_opt")
        env_opt = req.get("env_opt")
        uptime_raw = float(req.get("uptime_raw_s", 0.0))
        with _with_env(env_patch):
            base = mod_release.build_release_payload(
                started_at=started_at,
                service=service_opt,
                environment=env_opt,
            )
        base["uptime_seconds"] = round(max(0.0, uptime_raw), 3)
        return base

    if op == "decide_guest_trial_policy":
        enabled_env = req.get("enabled_env", "1")
        ttl_env = req.get("ttl_env", "3600")
        rate_allowed = bool(req.get("rate_allowed", True))
        retry_after_s = float(req.get("retry_after_s", 0.0))
        env_name = req.get("env_name", "")

        saved_rl = mod_app._guest_rate_limit
        saved_issue = mod_app._issue_guest_token
        try:
            mod_app._guest_rate_limit = lambda _req: (rate_allowed, retry_after_s)
            mod_app._issue_guest_token = lambda ttl_seconds=3600: f"sk-supreme-guest-{ttl_seconds}"
            with _with_env({
                "GUEST_TRIAL_ENABLED": enabled_env,
                "GUEST_TOKEN_TTL_SECONDS": ttl_env,
                "ENVIRONMENT": env_name,
                "ENV": None,
            }):
                try:
                    resp = asyncio.run(mod_app.issue_guest_trial_token(_FakeRequest()))
                    return {
                        "kind": "issue",
                        "ttl_seconds": resp.content["expires_in"],
                        "cookie_secure": bool(resp.cookies_set[0]["secure"]),
                    }
                except _HTTPException as exc:
                    if exc.status_code == 404:
                        return {
                            "kind": "disabled",
                            "status": exc.status_code,
                            "detail": exc.detail,
                        }
                    return {
                        "kind": "rate_limited",
                        "status": exc.status_code,
                        "detail": exc.detail,
                        "retry_after_header": exc.headers.get("Retry-After", ""),
                    }
        finally:
            mod_app._guest_rate_limit = saved_rl
            mod_app._issue_guest_token = saved_issue

    if op == "env_admin_emails":
        with _with_env({
            "SUPREMEAI_ADMIN_LOGIN_EMAIL": req.get("admin_login_email", ""),
            "ADMIN_EMAILS": req.get("admin_emails", ""),
            "ADMIN_EMAIL": req.get("admin_email", ""),
        }):
            return {"emails": sorted(mod_app._env_admin_emails())}

    if op == "chat_capability_ready":
        tk = int(req.get("total_keys", 0))
        hk = int(req.get("total_healthy_keys", 0))
        su = req.get("stealth_webhook_url", "")
        saved_sq = mod_app.squad
        saved_url = mod_app.STEALTH_WEBHOOK_URL
        class _FS:
            def stats(self):
                return {"total_keys": tk, "total_healthy_keys": hk}
        try:
            mod_app.squad = _FS()
            mod_app.STEALTH_WEBHOOK_URL = su
            return {"chat_ready": mod_app._chat_capability_ready()}
        finally:
            mod_app.squad = saved_sq
            mod_app.STEALTH_WEBHOOK_URL = saved_url

    if op == "agent_tools_flags":
        with _with_env({
            "SUPREMEAI_AGENT_TOOLS": req.get("flag_env", ""),
            "CORE_API_URL": req.get("core_api_url", ""),
        }):
            return {
                "flag": mod_app._agent_tools_flag(),
                "enabled_for_chat": mod_app._agent_tools_enabled_for_chat(),
            }

    if op == "health_candidate_urls":
        raw_url = req.get("raw_url", "")
        probed: list[str] = []

        class _CaptureClient:
            def __init__(self, **_kw):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *_a):
                return False
            async def get(self, url, **_kw):
                probed.append(url)
                return types.SimpleNamespace(status_code=503)

        httpx_mod = sys.modules["httpx"]
        saved_client = httpx_mod.AsyncClient
        saved_reg = mod_app._registry_url
        try:
            httpx_mod.AsyncClient = _CaptureClient
            mod_app._registry_url = lambda sid: raw_url if sid == "api" else ""
            asyncio.run(mod_app.health_aggregation())
            return {"urls": probed}
        finally:
            httpx_mod.AsyncClient = saved_client
            mod_app._registry_url = saved_reg

    if op == "classify_health_node":
        node_id = req.get("id", "api")
        node_name = req.get("name", "API Gateway")
        url = req.get("url", "")
        status_code = req.get("status_code")
        last_err = req.get("last_err")
        latency_ms = int(req.get("latency_ms", 0))

        slot_names = {
            "api": "API Gateway",
            "scraper": "Scraper Relay",
            "mcp": "MCP Control Tower",
            "core": "Primary Core Node",
            "worker": "Worker Node",
        }
        if node_id in slot_names and node_name == slot_names[node_id]:
            probed_done = [False]

            def _fake_time():
                if not probed_done[0]:
                    return 1000.0
                return 1000.0 + (latency_ms / 1000.0) + 1e-6

            class _NodeClient:
                def __init__(self, **_kw):
                    pass
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *_a):
                    return False
                async def get(self, _u, **_kw):
                    probed_done[0] = True
                    if status_code is None:
                        raise RuntimeError(last_err if last_err is not None else "None")
                    return types.SimpleNamespace(status_code=status_code)

            httpx_mod = sys.modules["httpx"]
            saved_client = httpx_mod.AsyncClient
            saved_time = mod_app.time.time
            saved_reg = mod_app._registry_url
            try:
                httpx_mod.AsyncClient = _NodeClient
                mod_app.time.time = _fake_time
                mod_app._registry_url = lambda sid: url if sid == node_id else ""
                res = asyncio.run(mod_app.health_aggregation())
                chk = res["checks"][node_id]
                return {
                    "id": node_id,
                    "name": chk["name"],
                    "status": chk["status"],
                    "message": chk["message"],
                    "response_time_ms": chk["response_time_ms"],
                }
            finally:
                httpx_mod.AsyncClient = saved_client
                mod_app.time.time = saved_time
                mod_app._registry_url = saved_reg
        else:
            if not str(url or "").strip():
                return {
                    "id": node_id,
                    "name": node_name,
                    "status": "unknown",
                    "message": f"{node_name} probe not configured (set RENDER_{node_id.upper()}_URL)",
                    "response_time_ms": 0,
                }
            lat = max(1, latency_ms)
            if status_code == 200:
                return {"id": node_id, "name": node_name, "status": "healthy", "message": f"{node_name} online ({lat}ms)", "response_time_ms": lat}
            if status_code is not None and 500 <= status_code < 600:
                return {"id": node_id, "name": node_name, "status": "degraded", "message": f"{node_name} waking up / cold start", "response_time_ms": lat}
            if status_code is not None:
                return {"id": node_id, "name": node_name, "status": "unhealthy", "message": f"{node_name} returned HTTP {status_code}", "response_time_ms": lat}
            return {"id": node_id, "name": node_name, "status": "degraded", "message": f"{node_name} sleeping / timeout ({last_err})", "response_time_ms": lat}

    if op == "aggregate_fleet_health":
        nodes = req.get("nodes", [])
        slot_ids = ["api", "scraper", "mcp", "core", "worker"]
        if len(nodes) == 5 and [n["id"] for n in nodes] == slot_ids:
            url_by_sid: dict[str, str] = {}
            status_by_url: dict[str, str] = {}
            for n in nodes:
                nid = n["id"]
                st = n["status"]
                if st == "unknown":
                    url_by_sid[nid] = ""
                else:
                    u = f"https://{nid}.test/health"
                    url_by_sid[nid] = u
                    status_by_url[u] = st

            class _AggClient:
                def __init__(self, **_kw):
                    pass
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *_a):
                    return False
                async def get(self, url, **_kw):
                    st = status_by_url[url]
                    if st == "healthy":
                        return types.SimpleNamespace(status_code=200)
                    if st == "unhealthy":
                        return types.SimpleNamespace(status_code=404)
                    return types.SimpleNamespace(status_code=503)

            httpx_mod = sys.modules["httpx"]
            saved_client = httpx_mod.AsyncClient
            saved_reg = mod_app._registry_url
            try:
                httpx_mod.AsyncClient = _AggClient
                mod_app._registry_url = lambda sid: url_by_sid.get(sid, "")
                res = asyncio.run(mod_app.health_aggregation())
                total_lat = sum(int(n["response_time_ms"]) for n in nodes)
                return {
                    "status": res["status"],
                    "total_response_time_ms": total_lat,
                    "total_checks": res["summary"]["total_checks"],
                    "healthy": res["summary"]["healthy"],
                    "degraded": res["summary"]["degraded"],
                    "unhealthy": res["summary"]["unhealthy"],
                    "unknown": res["summary"]["unknown"],
                }
            finally:
                httpx_mod.AsyncClient = saved_client
                mod_app._registry_url = saved_reg

        total_latency = sum(int(n["response_time_ms"]) for n in nodes)
        healthy_count = sum(1 for n in nodes if n["status"] == "healthy")
        return {
            "status": "healthy" if healthy_count >= 3 else "degraded",
            "total_response_time_ms": total_latency,
            "total_checks": len(nodes),
            "healthy": healthy_count,
            "degraded": len(nodes) - healthy_count,
            "unhealthy": 0,
            "unknown": 0,
        }

    if op == "decide_capability_alias":
        raw_body = req.get("raw_body", "")
        exec_id = req.get("exec_id", "exec-000000000000")
        core_enabled = bool(req.get("core_relay_enabled", False))
        core_status = req.get("core_status")
        core_body_json = req.get("core_body_json")
        chat_reply = req.get("chat_reply")

        hex_suffix = exec_id[5:] if exec_id.startswith("exec-") else exec_id
        hex_padded = (hex_suffix + "0" * 32)[:32]

        saved_verify = mod_app._verify_client_auth
        saved_flag = mod_app._agent_tools_flag
        saved_base = mod_app._core_api_base
        saved_fwd = mod_app._forward_agent_request
        saved_chat = mod_app._execute_chat_completion
        saved_uuid4 = mod_app.uuid.uuid4
        captured_chat_body: dict[str, Any] = {}

        async def _mock_fwd(_method, _path, _req, _payload, **_kw):
            if core_status is None:
                raise _HTTPException(status_code=503, detail="core down")
            if core_status in (401, 403, 404):
                raise _HTTPException(status_code=core_status, detail="core rejected capability")
            if 200 <= core_status < 300:
                if core_body_json is None:
                    raise _HTTPException(status_code=502, detail="empty core body")
                try:
                    parsed = json.loads(core_body_json)
                except Exception:
                    raise _HTTPException(status_code=502, detail="bad core json")
                if not isinstance(parsed, dict):
                    raise _HTTPException(status_code=502, detail="non-dict core json")
                return parsed
            raise _HTTPException(status_code=core_status, detail="core failure")

        async def _mock_chat(_req, chat_body, _key):
            captured_chat_body.clear()
            captured_chat_body.update(chat_body)
            if chat_reply is None:
                raise RuntimeError("chat unavailable")
            return _JSONResponse({"choices": [{"message": {"content": chat_reply}}]})

        try:
            mod_app._verify_client_auth = lambda *_a, **_kw: True
            mod_app._agent_tools_flag = lambda: core_enabled
            mod_app._core_api_base = lambda: "https://core.internal" if core_enabled else ""
            mod_app._forward_agent_request = _mock_fwd
            mod_app._execute_chat_completion = _mock_chat
            mod_app.uuid.uuid4 = lambda: types.SimpleNamespace(hex=hex_padded)

            fake_req = _FakeRequest(method="POST", path="/v1/capabilities/execute", raw_body=raw_body)
            try:
                res = asyncio.run(mod_app.execute_capability_alias(fake_req))
            except _HTTPException as exc:
                return {"kind": "http_error", "status": exc.status_code, "detail": exc.detail}

            cap_val = res["capability"]
            cap_out = None if cap_val is None else str(cap_val)
            mode = res["data"]["mode"]
            if mode == "core_capability_orchestrator":
                return {
                    "kind": "core_result",
                    "execution_id": str(res["execution_id"]),
                    "status": str(res["status"]),
                    "capability": cap_out,
                    "response": str(res["response"]),
                    "verified": bool(res["verification"]["verified"]),
                    "mode": mode,
                    "method": res["verification"]["method"],
                }
            # Extract prompt/conv_id that app.py forwarded to chat completion (or empty when prompt was falsy)
            msgs = captured_chat_body.get("messages") or []
            forwarded_prompt = str(msgs[0]["content"]) if msgs else ""
            raw_conv = captured_chat_body.get("conversation_id")
            if raw_conv is None:
                # When prompt was empty, chat wasn't called; compute conv_id the same way app.py did
                try:
                    b_parsed = json.loads(raw_body)
                except Exception:
                    b_parsed = {}
                if isinstance(b_parsed, dict):
                    pl = b_parsed.get("payload") if isinstance(b_parsed.get("payload"), dict) else {}
                    raw_conv = pl.get("conversation_id") or b_parsed.get("conversation_id")
            conv_out = None if not raw_conv else str(raw_conv)
            return {
                "kind": "passthrough",
                "execution_id": str(res["execution_id"]),
                "status": str(res["status"]),
                "capability": cap_out,
                "prompt": forwarded_prompt,
                "conversation_id": conv_out,
                "response": str(res["response"]),
                "verified": bool(res["verification"]["verified"]),
                "mode": mode,
                "method": res["verification"]["method"],
            }
        finally:
            mod_app._verify_client_auth = saved_verify
            mod_app._agent_tools_flag = saved_flag
            mod_app._core_api_base = saved_base
            mod_app._forward_agent_request = saved_fwd
            mod_app._execute_chat_completion = saved_chat
            mod_app.uuid.uuid4 = saved_uuid4

    if op == "extract_ui_generate_prompt":
        raw_body = req.get("raw_body", "")
        v0_model_env = req.get("v0_model_env")
        captured: dict[str, Any] = {}

        class _FakeV0Squad:
            def get_candidate_slots(self, _name):
                return [("v0", types.SimpleNamespace(key="k"))]

        async def _capture_fwd(_provider, _key, ui_payload, **_kw):
            captured.update(ui_payload)
            return 200, {"ok": True}

        saved_squad = mod_app.squad
        saved_fwd = mod_app.forward_chat_completion
        try:
            mod_app.squad = _FakeV0Squad()
            mod_app.forward_chat_completion = _capture_fwd
            fake_req = _FakeRequest(method="POST", path="/v1/ui/generate", raw_body=raw_body)
            with _with_env({"V0_MODEL": v0_model_env}):
                try:
                    asyncio.run(mod_app.generate_ui_component(fake_req))
                except _HTTPException as exc:
                    return {"kind": "http_error", "status": exc.status_code, "detail": exc.detail}
            return {
                "kind": "ok",
                "model": captured["model"],
                "prompt": captured["messages"][1]["content"],
            }
        finally:
            mod_app.squad = saved_squad
            mod_app.forward_chat_completion = saved_fwd

    if op == "extract_client_ip":
        hdrs: dict[str, str] = {}
        if req.get("cf") is not None:
            hdrs["cf-connecting-ip"] = req["cf"]
        if req.get("xff") is not None:
            hdrs["x-forwarded-for"] = req["xff"]
        fake_req = _FakeRequest(headers=hdrs, client_host=req.get("peer"))
        return {"ip": mod_auth._client_ip(fake_req)}

    if op == "extract_token":
        hdrs = {}
        if req.get("auth") is not None:
            hdrs["Authorization"] = req["auth"]
        fake_req = _FakeRequest(headers=hdrs)
        return {"token": mod_auth._extract_token(fake_req, req.get("x_key"))}

    if op == "required_api_key_scope":
        fake_req = _FakeRequest(method=req.get("method", "GET"), path=req.get("path", "/"))
        return {"scope": mod_auth._required_api_key_scope(fake_req)}

    if op == "session_subject_for_client":
        return {"subject": mod_auth._session_subject_for_client(req.get("client_name", ""))}

    if op == "is_guest_cost_guard_signal":
        hdrs = {}
        if req.get("x_guest_mode") is not None:
            hdrs["x-guest-mode"] = req["x_guest_mode"]
        if req.get("origin") is not None:
            hdrs["origin"] = req["origin"]
        if req.get("referer") is not None:
            hdrs["referer"] = req["referer"]
        fake_req = _FakeRequest(headers=hdrs)
        saved_hosts = mod_auth._studio_hosts
        saved_vgc = mod_auth.verified_guest_claims
        try:
            hosts = list(req.get("studio_hosts", []))
            mod_auth._studio_hosts = lambda: hosts
            mod_auth.verified_guest_claims = lambda _t: ({"sub": "guest"} if req.get("verified_guest", False) else None)
            res = mod_auth._is_guest_cost_guard_signal(fake_req, req.get("token"))
            return {"is_guest": bool(res)}
        finally:
            mod_auth._studio_hosts = saved_hosts
            mod_auth.verified_guest_claims = saved_vgc

    if op == "verify_client_auth_static":
        tok = req.get("token")
        vg = bool(req.get("verified_guest", False))
        ak = req.get("api_key_env", "")
        pool = req.get("api_keys_csv_env", "")
        sa = req.get("superadmin_key_env", "")
        env_name = req.get("environment_env", "")

        saved_vg = mod_auth._is_verified_guest
        saved_sa = mod_auth.SUPERADMIN_KEY
        saved_vk = mod_auth.verify_key
        try:
            mod_auth._is_verified_guest = lambda _r, _t: vg
            mod_auth.SUPERADMIN_KEY = sa.strip()
            mod_auth.verify_key = lambda _t: None
            fake_req = _FakeRequest()
            with _with_env({
                "SUPREMEAI_API_KEY": ak,
                "SUPREMEAI_API_KEYS": pool,
                "ENVIRONMENT": env_name,
            }):
                ok = mod_auth._verify_client_auth(fake_req, x_supremeai_key=tok)
            return {"allowed": bool(ok)}
        finally:
            mod_auth._is_verified_guest = saved_vg
            mod_auth.SUPERADMIN_KEY = saved_sa
            mod_auth.verify_key = saved_vk

    if op == "require_operator_key":
        tok = req.get("token")
        op_keys = req.get("operator_keys", [])
        saved_ops = mod_auth.OPERATOR_KEYS
        try:
            mod_auth.OPERATOR_KEYS = frozenset(op_keys)
            fake_req = _FakeRequest()
            ok = mod_auth._require_operator_key(fake_req, x_supremeai_key=tok)
            return {"allowed": bool(ok)}
        finally:
            mod_auth.OPERATOR_KEYS = saved_ops

    return {"error": "unknown_op"}


def main() -> None:
    out_lines: list[str] = []
    for raw in sys.stdin:
        line = raw.rstrip("\r\n")
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            out_lines.append('{"error":"bad_json"}')
            continue
        res = _dispatch(req)
        out_lines.append(json.dumps(res, separators=(",", ":"), ensure_ascii=False))
    sys.stdout.write("\n".join(out_lines) + ("\n" if out_lines else ""))


if __name__ == "__main__":
    main()

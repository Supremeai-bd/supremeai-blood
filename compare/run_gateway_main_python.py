#!/usr/bin/env python3
"""Parity runner executing unmodified reference/python/gateway_pkg/main.py.

Installs a minimal pure-stdlib FastAPI + httpx shim so the real upstream
`apps/gateway/main.py` runs unmodified in Python 3.12 stdlib (matching CI,
which installs no third-party Python packages).
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import types
from contextlib import contextmanager
from typing import Any


# ---------------------------------------------------------------------------
# Minimal stdlib shim for httpx + fastapi (zero third-party dependencies)
# ---------------------------------------------------------------------------

def _install_stdlib_shims() -> None:
    hx = types.ModuleType("httpx")

    class _AsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    class _HTTPError(Exception):
        pass

    class _Timeout:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    class _Limits:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    hx.AsyncClient = _AsyncClient
    hx.HTTPError = _HTTPError
    hx.Timeout = _Timeout
    hx.Limits = _Limits
    sys.modules["httpx"] = hx

    class Headers(dict):
        def __init__(self, d: dict[str, str] | None = None) -> None:
            super().__init__({k.lower(): v for k, v in (d or {}).items()})

        def get(self, k: str, default: Any = None) -> Any:
            return super().get(k.lower(), default)

    class State:
        pass

    class Client:
        def __init__(self, host: str) -> None:
            self.host = host

    class Request:
        def __init__(
            self,
            headers: dict[str, str] | None = None,
            body: bytes = b"",
            chunks: list[bytes] | None = None,
            host: str | None = None,
            query_params: dict[str, str] | None = None,
            method: str = "POST",
            path: str = "/",
        ) -> None:
            self.headers = Headers(headers)
            self._body = body
            self._chunks = chunks if chunks is not None else ([body] if body else [])
            self.client = Client(host) if host is not None else None
            self.state = State()
            self.query_params = dict(query_params or {})
            self.method = method
            self.url = types.SimpleNamespace(path=path)

        async def stream(self):
            for c in self._chunks:
                yield c

        async def json(self) -> Any:
            return json.loads(self._body)

    class Response:
        def __init__(
            self,
            content: Any = "",
            status_code: int = 200,
            headers: dict[str, str] | None = None,
            media_type: str | None = None,
        ) -> None:
            self.content = content
            self.status_code = status_code
            self.headers = dict(headers or {})
            self.media_type = media_type

    class JSONResponse(Response):
        def __init__(
            self,
            content: Any,
            status_code: int = 200,
            headers: dict[str, str] | None = None,
        ) -> None:
            super().__init__(
                content=content,
                status_code=status_code,
                headers=headers,
                media_type="application/json",
            )

    class StreamingResponse(Response):
        def __init__(
            self,
            content: Any,
            status_code: int = 200,
            headers: dict[str, str] | None = None,
            media_type: str | None = None,
        ) -> None:
            super().__init__(
                content=content,
                status_code=status_code,
                headers=headers,
                media_type=media_type,
            )

    class FastAPI:
        def __init__(self, **kw: Any) -> None:
            self.state = State()
            self.routes: dict[tuple[str, str], Any] = {}
            self.middlewares: list[tuple[Any, dict[str, Any]]] = []
            self.exc_handlers: dict[Any, Any] = {}
            self.cors_kwargs: dict[str, Any] | None = None

        def add_middleware(self, cls: Any, **kw: Any) -> None:
            self.middlewares.append((cls, kw))
            if getattr(cls, "__name__", "") == "CORSMiddleware":
                self.cors_kwargs = kw

        def middleware(self, kind: str):
            def dec(fn: Any) -> Any:
                return fn

            return dec

        def include_router(self, r: Any) -> None:
            pass

        def get(self, path: str):
            def dec(fn: Any) -> Any:
                self.routes[("GET", path)] = fn
                return fn

            return dec

        def post(self, path: str):
            def dec(fn: Any) -> Any:
                self.routes[("POST", path)] = fn
                return fn

            return dec

        def exception_handler(self, exc: Any):
            def dec(fn: Any) -> Any:
                self.exc_handlers[exc] = fn
                return fn

            return dec

    class CORSMiddleware:
        pass

    fa = types.ModuleType("fastapi")
    fa.FastAPI = FastAPI
    fa.Request = Request
    fa.Response = Response
    far = types.ModuleType("fastapi.responses")
    far.JSONResponse = JSONResponse
    far.StreamingResponse = StreamingResponse
    fam = types.ModuleType("fastapi.middleware")
    famc = types.ModuleType("fastapi.middleware.cors")
    famc.CORSMiddleware = CORSMiddleware
    sys.modules.update(
        {
            "fastapi": fa,
            "fastapi.responses": far,
            "fastapi.middleware": fam,
            "fastapi.middleware.cors": famc,
        }
    )


def _load_gateway_main():
    import logging

    logging.disable(logging.CRITICAL)
    _install_stdlib_shims()
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    base = os.path.join(repo_root, "reference", "python")
    gw_dir = os.path.join(base, "gateway_pkg")

    gw = types.ModuleType("gateway")
    gw.__path__ = [gw_dir]
    sys.modules["gateway"] = gw
    svc = types.ModuleType("gateway.service")
    svc.__path__ = [os.path.join(gw_dir, "service")]
    sys.modules["gateway.service"] = svc

    def load_as(name: str, path: str):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    load_as("gateway.sanitization", os.path.join(base, "sanitization.py"))
    load_as("gateway.circuit_breaker", os.path.join(base, "circuit_breaker.py"))
    load_as("gateway.service.key_type_policy", os.path.join(gw_dir, "service", "key_type_policy.py"))
    cfg_mod = load_as("gateway.config", os.path.join(gw_dir, "config.py"))
    rl_mod = load_as("gateway.rate_limit", os.path.join(base, "rl_pkg", "rate_limit.py"))
    load_as("gateway.service.adaptive_routing", os.path.join(gw_dir, "service", "adaptive_routing.py"))
    pc_mod = load_as("gateway.provider_chain", os.path.join(gw_dir, "provider_chain.py"))
    load_as("gateway.memory", os.path.join(gw_dir, "memory.py"))

    for stub in (
        "gateway.admin_auth",
        "gateway.service.frontend_compat",
        "gateway.service.cors_guard",
        "gateway.metrics_exporter",
        "gateway.service.brain_adapter",
        "gateway.stealth_webhook",
    ):
        sm = types.ModuleType(stub)
        sm.router = object()
        sm.GatewayStrictCorsMiddleware = type("GatewayStrictCorsMiddleware", (), {})
        sm.record_request = lambda *a, **k: None
        sm.render_metrics = lambda: ("# metrics\n", "text/plain")
        sm.schedule_experience_record = lambda *a, **k: None
        sm.attach_verification_label = lambda *a, **k: None
        sm.forward_stealth_webhook = lambda *a, **k: None
        sys.modules[stub] = sm

    main_mod = load_as("gateway.main", os.path.join(gw_dir, "main.py"))
    return main_mod, cfg_mod, rl_mod, pc_mod


@contextmanager
def _patched_env(updates: dict[str, str | None]):
    saved = {k: os.environ.get(k) for k in updates}
    try:
        for k, v in updates.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _fmt_err(resp: Any) -> dict[str, Any]:
    e = resp.content["error"]
    return {
        "status": resp.status_code,
        "type": e["type"],
        "code": e["code"],
        "message": e["message"],
        "param": e["param"],
        "headers": dict(resp.headers),
    }


def _compact(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _canon_json_str(raw: str) -> str:
    return json.dumps(json.loads(raw), separators=(",", ":"), ensure_ascii=False)


def _parse_sse_frame(raw: str) -> dict[str, str]:
    ev = ""
    data = ""
    for line in raw.split("\n"):
        if line.startswith("event: "):
            ev = line[7:]
        elif line.startswith("data: "):
            data = line[6:]
    if data != "[DONE]":
        data = _canon_json_str(data)
    return {"event": ev, "data": data}


class _FakeCapRouter:
    def __init__(self, caps: list[dict[str, str]]) -> None:
        self._caps = {c["name"]: c for c in caps}

    def capabilities(self) -> list[str]:
        return list(self._caps.keys())

    def select(self, name: str):
        c = self._caps.get(name)
        if c is None:
            return types.SimpleNamespace(account=None)
        return types.SimpleNamespace(
            account=types.SimpleNamespace(
                provider=c["provider"], model=c["model"], alias=c["alias"]
            )
        )

    def record_success(self, *a: Any, **k: Any) -> None:
        pass

    def record_failure(self, *a: Any, **k: Any) -> None:
        pass


class _CaptureMemoryStore:
    def __init__(self) -> None:
        self.degraded = False
        self.last_store: dict[str, Any] | None = None
        self.last_search: dict[str, Any] | None = None

    def store(self, text: str, *, namespace: str = "default", metadata: dict | None = None, item_id: str | None = None):
        self.last_store = {
            "text": text,
            "namespace": namespace,
            "id": item_id,
            "metadata": _compact(metadata or {}),
        }
        return types.SimpleNamespace(id=item_id or "auto-id", namespace=namespace, created=0.0, to_dict=lambda: {})

    def search(self, query: str, *, top_k: int = 5, namespace: str | None = None, threshold: float = 0.0):
        self.last_search = {
            "query": query,
            "top_k": top_k,
            "namespace": namespace,
            "score_threshold": float(threshold),
        }
        return []


async def _dispatch(req: dict[str, Any], main_mod: Any, cfg_mod: Any, rl_mod: Any, pc_mod: Any) -> dict[str, Any]:
    Request = sys.modules["fastapi"].Request
    Response = sys.modules["fastapi"].Response
    op = req.get("op", "")

    if op == "parse_limit":
        with _patched_env({"_SUPREMEAI_TEST_LIMIT": req.get("raw")}):
            return {"value": main_mod._limit("_SUPREMEAI_TEST_LIMIT", req["default"])}

    if op == "check_body_size":
        headers = {}
        if req.get("content_length") is not None:
            headers["Content-Length"] = req["content_length"]
        chunks = [b"x" * int(n) for n in req.get("chunks", [])]
        r = Request(headers=headers, chunks=chunks)
        body_or_none, err = await main_mod._read_limited_body(r, int(req["limit"]))
        if err is not None:
            return {"ok": False, "err": _fmt_err(err)}
        return {"ok": True, "total": len(body_or_none)}

    if op == "make_error":
        resp = main_mod.error_response(
            int(req["status"]),
            err_type=req["err_type"],
            code=req["code"],
            message=req["message"],
            param=req.get("param"),
        )
        return {"err": _fmt_err(resp)}

    if op == "redact_ledger":
        return {"entries": main_mod._redact_ledger(req.get("entries", []))}

    if op == "authenticate":
        cfg = cfg_mod.parse_routing_policy(req["policy"], env=req.get("env") or {})
        headers = {}
        if req.get("key_header") is not None:
            headers["X-SupremeAI-Key"] = req["key_header"]
        r = Request(headers=headers)
        err = main_mod.authenticate(r, cfg)
        if err is not None:
            return {"ok": False, "err": _fmt_err(err)}
        rec = r.state.key_record
        return {
            "ok": True,
            "owner": rec.owner,
            "scopes": sorted(rec.scopes),
            "is_guest": rec.owner == "guest",
            "max_requests": rec.max_requests,
            "window_seconds": rec.window_seconds,
        }

    if op == "require_scope":
        r = Request()
        if req.get("has_identity", True):
            r.state.key_record = cfg_mod.ApiKeyRecord(
                owner=req.get("owner", "u"),
                scopes=frozenset(req.get("scopes", [])),
            )
        err = main_mod.require_scope(r, req["scope"])
        if err is not None:
            return {"ok": False, "err": _fmt_err(err)}
        return {"ok": True}

    if op == "client_ip":
        headers = {}
        if req.get("xff") is not None:
            headers["X-Forwarded-For"] = req["xff"]
        r = Request(headers=headers, host=req.get("peer_host"))
        return {"ip": main_mod._client_ip(r)}

    if op == "rate_limit_bucket":
        headers = {}
        if req.get("xff") is not None:
            headers["X-Forwarded-For"] = req["xff"]
        r = Request(headers=headers, host=req.get("peer_host"))
        owner = req.get("owner")
        if owner is not None:
            r.state.key_record = cfg_mod.ApiKeyRecord(owner=owner, scopes=frozenset({"chat"}))
        global_lim = rl_mod.SlidingWindowLimiter(window_s=60, max_requests=100)
        key_lims = {
            ov: rl_mod.SlidingWindowLimiter(window_s=60, max_requests=7)
            for ov in req.get("override_owners", [])
        }
        # Exact `limit_request` selection line from main.py:1563:
        rec = getattr(r.state, "key_record", None)
        own = getattr(rec, "owner", None)
        active = key_lims.get(own, global_lim) if own else global_lim
        reported_override = active is not global_lim
        await main_mod.check_rate_limit(r, global_lim, key_lims)
        # Inspect which limiter received the bucket entry:
        enforced_override = False
        key_id = ""
        for ov, lim in key_lims.items():
            if lim._hits:
                enforced_override = True
                key_id = next(iter(lim._hits.keys()))
                break
        if not enforced_override and global_lim._hits:
            key_id = next(iter(global_lim._hits.keys()))
        return {
            "key_id": key_id,
            "enforced_override": enforced_override,
            "reported_override": reported_override,
        }

    if op == "rate_limit_headers":
        lim = rl_mod.SlidingWindowLimiter(window_s=60, max_requests=int(req["max_requests"]))
        dec = rl_mod.RateDecision(
            allowed=True,
            remaining=int(req["remaining"]),
            reset_epoch=int(req["reset_epoch"]),
            retry_after_s=None,
        )
        resp = Response()
        main_mod.rate_limit_headers(resp, lim, dec)
        return {"headers": dict(resp.headers)}

    if op == "build_429":
        lim = rl_mod.SlidingWindowLimiter(
            window_s=int(req["window_s"]),
            max_requests=int(req["max_requests"]),
        )
        dec = rl_mod.RateDecision(
            allowed=False,
            remaining=0,
            reset_epoch=int(req["reset_epoch"]),
            retry_after_s=req.get("retry_after_s"),
        )
        resp = main_mod.build_429(lim, dec)
        return {"err": _fmt_err(resp)}

    if op == "build_guest_daily_429":
        dec = rl_mod.RateDecision(
            allowed=False,
            remaining=0,
            reset_epoch=int(req["reset_epoch"]),
            retry_after_s=req.get("retry_after_s"),
        )

        class _RejectGuestLimiter:
            max_requests = int(req["max_requests"])

            async def check(self, key: str):
                return dec

        cfg = cfg_mod.parse_routing_policy(cfg_mod.canonical_fixture())

        async def _pass_gate(request, scope):
            return None

        r = Request(host="10.9.9.9", body=b"{}", method="POST", path="/v1/chat/completions")
        resp = await main_mod._chat_completions_impl(
            r,
            config=cfg,
            gate=_pass_gate,
            guest_daily_limiter=_RejectGuestLimiter(),
            capability_router=None,
            stream_fn=None,
            attempt_fn=None,
            circuit_breaker=None,
            attach_rate_headers=lambda req_, resp_: resp_,
        )
        return {"err": _fmt_err(resp)}

    if op == "build_cors_origins":
        with _patched_env(
            {
                "STUDIO_FRONTEND_URL": req.get("studio_url", ""),
                "SUPREMEAI_CORS_ORIGINS": req.get("extra_csv", ""),
            }
        ):
            app = main_mod._build_gateway_app(None)
        return {"origins": list(app.cors_kwargs["allow_origins"])}

    if op == "check_metrics_access":
        cfg = cfg_mod.parse_routing_policy(cfg_mod.canonical_fixture())
        app = main_mod.create_app(cfg)
        headers = {}
        if req.get("supplied") is not None:
            headers["X-Metrics-Token"] = req["supplied"]
        with _patched_env({"METRICS_SCRAPE_TOKEN": req.get("expected", "")}):
            resp = await app.routes[("GET", "/metrics")](Request(headers=headers, method="GET", path="/metrics"))
        return {"allowed": resp.status_code == 200}

    if op == "health_and_models":
        cfg = cfg_mod.parse_routing_policy(req["policy"], env=req.get("env") or {})
        models_key = None
        for kid, rec in cfg.api_keys.items():
            if "models" in rec.scopes:
                models_key = kid
                break
        if models_key is None:
            cfg = cfg_mod.GatewayConfig(
                chains=cfg.chains,
                default_chain=cfg.default_chain,
                rate_limit_window_s=cfg.rate_limit_window_s,
                rate_limit_max_requests=max(cfg.rate_limit_max_requests, 1000),
                api_keys={
                    **cfg.api_keys,
                    "supremeai-key-parity-models-000": cfg_mod.ApiKeyRecord(
                        owner="parity", scopes=frozenset({"models"})
                    ),
                },
            )
            models_key = "supremeai-key-parity-models-000"
        app = main_mod.create_app(cfg)
        ready_fn = app.routes[("GET", "/health/ready")]
        mem_mod = sys.modules["gateway.memory"]
        for cell in ready_fn.__closure__ or ():
            if isinstance(cell.cell_contents, mem_mod.MemoryStore):
                cell.cell_contents.degraded = bool(req.get("memory_degraded", False))
        h_resp = await app.routes[("GET", "/health")]()
        r_resp = await ready_fn()
        m_req = Request(headers={"X-SupremeAI-Key": models_key}, method="GET", path="/v1/models")
        main_mod.authenticate(m_req, cfg)
        m_resp = await app.routes[("GET", "/v1/models")](m_req)
        h_data = h_resp.content if hasattr(h_resp, "content") else h_resp
        return {
            "chains": list(h_data["chains"]),
            "ready_status": r_resp.status_code,
            "readiness": r_resp.content["status"],
            "degraded": bool(r_resp.content["degraded"]),
            "models": [m["id"] for m in m_resp.content["data"]],
        }

    if op == "sse_frame":
        return {"frame": main_mod.sse_frame(req["event"], req["data"])}

    if op == "openai_chunk":
        raw = main_mod.openai_chunk(
            req["completion_id"],
            int(req["created"]),
            req["model"],
            req.get("delta"),
            req.get("finish_reason"),
        )
        return {"chunk": _canon_json_str(raw)}

    if op == "relay_stream":
        chain = [
            cfg_mod.Endpoint(provider=e["provider"], model=e["model"])
            for e in req.get("chain", [])
        ]
        streams_spec = req.get("streams", [])
        ep_to_idx = {(ep.provider, ep.model): i for i, ep in enumerate(chain)}
        call_idx = {"n": 0}

        async def fake_stream(ep, payload):
            idx = call_idx["n"]
            call_idx["n"] += 1
            evs = streams_spec[idx] if idx < len(streams_spec) else []
            for ev in evs:
                kind = ev["kind"]
                if kind == "chunk":
                    yield {
                        "type": "chunk",
                        "delta": ev.get("delta"),
                        "finish_reason": ev.get("finish_reason"),
                    }
                elif kind == "error":
                    yield {"type": "error", "message": ev.get("message", "")}
                    return
                elif kind == "exc":
                    raise RuntimeError(ev.get("message", ""))

        created = int(req["created"])
        orig_time = main_mod.time.time
        main_mod.time.time = lambda: float(created)
        try:
            frames = []
            async for raw in main_mod.relay_stream(chain, b"{}", req["completion_id"], fake_stream):
                frames.append(_parse_sse_frame(raw))
        finally:
            main_mod.time.time = orig_time
        return {"frames": frames}

    if op == "parse_completion":
        ep = cfg_mod.Endpoint(provider="openai", model="gpt-4o")
        att = pc_mod.AttemptResult(
            endpoint=ep,
            status=200,
            body=req["body"].encode("utf-8"),
            headers={},
            latency_ms=1.0,
        )
        try:
            body = main_mod.parse_completion_response(att)
        except TypeError as exc:
            return {"ok": False, "kind": "TypeError", "msg": str(exc)}
        except ValueError as exc:
            return {"ok": False, "kind": "ValueError", "msg": str(exc)}
        choices = body["choices"]
        first_content = ""
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            msg = choices[0].get("message")
            if isinstance(msg, dict) and "content" in msg:
                c = msg["content"]
                first_content = c if isinstance(c, str) else ("None" if c is None else ("True" if c is True else ("False" if c is False else (str(c) if isinstance(c, (int, float)) else _compact(c)))))
        usage = body.get("usage")
        return {
            "ok": True,
            "choices": _compact(choices),
            "usage": None if usage is None else _compact(usage),
            "first_content": first_content,
        }

    if op == "chat_route":
        cfg = cfg_mod.parse_routing_policy(req["policy"], env=req.get("env") or {})
        caps = req.get("capabilities") or []
        cap_router = _FakeCapRouter(caps) if caps else None
        captured: dict[str, Any] = {}

        async def cap_attempt(ep, payload):
            if "chain" not in captured:
                captured["chain"] = []
                captured["payload"] = json.loads(payload)
            captured["chain"].append(f"{ep.provider}/{ep.model}")
            return pc_mod.AttemptResult(
                endpoint=ep,
                status=200,
                body=b'{"choices":[{"message":{"content":"ok"}}]}',
                headers={},
                latency_ms=1.0,
            )

        async def cap_stream(ep, payload):
            if "chain" not in captured:
                captured["chain"] = []
                captured["payload"] = json.loads(payload)
            captured["chain"].append(f"{ep.provider}/{ep.model}")
            yield {"type": "chunk", "delta": {"content": "ok"}, "finish_reason": "stop"}

        # For multi-endpoint static chains we want the FULL planned chain, not just ep[0]
        # when ep[0] succeeds — so let attempt/stream fail with 503? No: we can inspect
        # `config.chain_for` OR record all endpoints by having attempt_fn return 502 and
        # reading ledger! Even cleaner: record via cap_attempt failing with 502 ONLY if we want
        # all endpoints — wait: capability_router returns 1 endpoint; static chain returns all!
        # Let's fail with 503 in cap_attempt/cap_stream so execute_chain/relay_stream visits EVERY
        # endpoint in order and returns the complete chain!
        async def probe_attempt(ep, payload):
            captured.setdefault("chain", []).append(f"{ep.provider}/{ep.model}")
            captured.setdefault("payload", json.loads(payload))
            return pc_mod.AttemptResult(endpoint=ep, status=503, body=b"", headers={}, latency_ms=1.0)

        async def probe_stream(ep, payload):
            captured.setdefault("chain", []).append(f"{ep.provider}/{ep.model}")
            captured.setdefault("payload", json.loads(payload))
            yield {"type": "error", "message": "probe"}
            return

        with _patched_env(
            {
                "GATEWAY_MAX_REQUEST_BYTES": str(req.get("max_request_bytes", 1048576)),
                "GATEWAY_MAX_MESSAGES": str(req.get("max_messages", 200)),
            }
        ):
            app = main_mod.create_app(
                cfg,
                attempt_fn=probe_attempt,
                stream_fn=probe_stream,
                capability_router=cap_router,
            )
            headers: dict[str, str] = {}
            if req.get("key_header") is not None:
                headers["X-SupremeAI-Key"] = req["key_header"]
            if req.get("content_length") is not None:
                headers["Content-Length"] = req["content_length"]
            r = Request(
                headers=headers,
                body=req.get("body", "").encode("utf-8"),
                host="10.0.0.1",
                method="POST",
                path="/v1/chat/completions",
            )
            auth_err = main_mod.authenticate(r, cfg)
            if auth_err is not None:
                return {"ok": False, "err": _fmt_err(auth_err)}
            try:
                resp = await app.routes[("POST", "/v1/chat/completions")](r)
            except pc_mod.ProviderChainExhausted:
                resp = None
            if resp is not None:
                if isinstance(resp, sys.modules["fastapi.responses"].StreamingResponse):
                    async for _ in resp.content:
                        pass
                elif resp.status_code != 502:
                    return {"ok": False, "err": _fmt_err(resp)}
            pl = captured["payload"]
            fkeys = [k for k in main_mod.FORWARDED_KEYS if k in pl]
            return {
                "ok": True,
                "chain": captured["chain"],
                "stream": bool(pl["stream"]),
                "forwarded": fkeys,
                "cap": getattr(r.state, "capability_name", None),
                "alias": getattr(r.state, "capability_alias", None),
                "msg_count": len(pl["messages"]),
            }

    if op == "memory_store_req":
        cfg = cfg_mod.parse_routing_policy(cfg_mod.canonical_fixture())
        ms = _CaptureMemoryStore()
        lim = rl_mod.SlidingWindowLimiter(60, 10000)

        async def _lr(request):
            dec = rl_mod.RateDecision(allowed=True, remaining=9999, reset_epoch=1700000060, retry_after_s=None)
            return lim, dec

        r = Request(body=req.get("body", "").encode("utf-8"), host="10.0.0.2", method="POST", path="/v1/memory/store")
        resp = await main_mod._memory_store_endpoint_impl(
            r, config=cfg, limit_request=_lr, memory_store=ms, attach_rate_headers=lambda req_, resp_: resp_
        )
        if resp.status_code != 200:
            return {"ok": False, "err": _fmt_err(resp)}
        return {"ok": True, **ms.last_store}

    if op == "memory_search_post":
        cfg = cfg_mod.parse_routing_policy(cfg_mod.canonical_fixture())
        ms = _CaptureMemoryStore()
        lim = rl_mod.SlidingWindowLimiter(60, 10000)

        async def _lr(request):
            dec = rl_mod.RateDecision(allowed=True, remaining=9999, reset_epoch=1700000060, retry_after_s=None)
            return lim, dec

        r = Request(body=req.get("body", "").encode("utf-8"), host="10.0.0.3", method="POST", path="/v1/memory/search")
        resp = await main_mod._memory_search_endpoint_impl(
            r, config=cfg, limit_request=_lr, memory_store=ms, attach_rate_headers=lambda req_, resp_: resp_
        )
        if resp.status_code != 200:
            return {"ok": False, "err": _fmt_err(resp)}
        return {"ok": True, **ms.last_search}

    if op == "memory_search_get":
        cfg = cfg_mod.parse_routing_policy(cfg_mod.canonical_fixture())
        ms = _CaptureMemoryStore()
        lim = rl_mod.SlidingWindowLimiter(60, 10000)

        async def _lr(request):
            dec = rl_mod.RateDecision(allowed=True, remaining=9999, reset_epoch=1700000060, retry_after_s=None)
            return lim, dec

        qp: dict[str, str] = {}
        for k in ("q", "query", "top_k", "namespace"):
            if req.get(k) is not None:
                qp[k] = req[k]
        r = Request(query_params=qp, host="10.0.0.4", method="GET", path="/v1/memory/search")
        resp = await main_mod._memory_search_get_impl(
            r, config=cfg, limit_request=_lr, memory_store=ms, attach_rate_headers=lambda req_, resp_: resp_
        )
        if resp.status_code != 200:
            return {"ok": False, "err": _fmt_err(resp)}
        return {
            "ok": True,
            "query": ms.last_search["query"],
            "top_k": ms.last_search["top_k"],
            "namespace": ms.last_search["namespace"],
        }

    if op == "consensus_plan":
        cfg = cfg_mod.parse_routing_policy(req["policy"], env=req.get("env") or {})
        picks = []
        try:
            chain = cfg.chain_for("auto")
        except (cfg_mod.ConfigError, KeyError, ValueError):
            chain = ()
        for p in req.get("providers", []):
            found = None
            for ep in chain:
                if ep.provider == p:
                    found = f"{ep.provider}/{ep.model}"
                    break
            picks.append(found)
        return {"picks": picks}

    if op == "consensus_summary":
        san = sys.modules["gateway.sanitization"]
        out_resps = []
        ok_count = 0
        for s in req.get("slots", []):
            st = s.get("status")
            if st is not None and isinstance(st, int) and 200 <= st < 300:
                ok_count += 1
            err = s.get("error")
            err_red = san.sanitize_error_message(err)[:200] if err is not None else None
            out_resps.append(
                {
                    "provider": s["provider"],
                    "status": st,
                    "slot": s.get("slot"),
                    "error": err_red,
                }
            )
        return {"consensus_count": ok_count, "responses": out_resps}

    return {"error": "unknown_op"}


async def _main() -> None:
    main_mod, cfg_mod, rl_mod, pc_mod = _load_gateway_main()
    for raw_line in sys.stdin:
        line = raw_line.rstrip("\r\n")
        if not line:
            continue
        req = json.loads(line)
        res = await _dispatch(req, main_mod, cfg_mod, rl_mod, pc_mod)
        sys.stdout.write(_compact(res) + "\n")


if __name__ == "__main__":
    asyncio.run(_main())

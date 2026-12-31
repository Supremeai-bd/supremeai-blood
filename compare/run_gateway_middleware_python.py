#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/middleware/correlation_id.py
  - reference/python/gateway_pkg/middleware/http_header_middleware.py
  - reference/python/gateway_pkg/middleware/security_headers.py
  - reference/python/gateway_pkg/middleware/server_timing.py

Stdlib-only; reads JSON-lines from stdin, emits compact JSON-lines to stdout.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import pathlib
import sys
import types
from typing import Any

logging.disable(logging.CRITICAL)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MW_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "middleware"


# ---------------------------------------------------------------------------
# Minimal Starlette/FastAPI stdlib shims matching real Starlette MutableHeaders
# ---------------------------------------------------------------------------

class _MutableHeaders:
    """Exact Starlette MutableHeaders semantics over message['headers'] (list[(bytes, bytes)])."""

    def __init__(self, headers: Any = None, raw: Any = None, scope: dict | None = None):
        if scope is not None:
            self._list = scope.setdefault("headers", [])
        elif raw is not None:
            self._list = raw
        else:
            self._list = []

    def get(self, key: str, default: str | None = None) -> str | None:
        k = key.lower().encode("latin-1")
        for hk, hv in self._list:
            if hk.lower() == k:
                return hv.decode("latin-1")
        return default

    def __setitem__(self, key: str, value: str) -> None:
        set_key = key.lower().encode("latin-1")
        set_val = value.encode("latin-1")
        found_indexes = [i for i, (hk, _) in enumerate(self._list) if hk.lower() == set_key]
        for idx in reversed(found_indexes[1:]):
            del self._list[idx]
        if found_indexes:
            self._list[found_indexes[0]] = (set_key, set_val)
        else:
            self._list.append((set_key, set_val))

    def __delitem__(self, key: str) -> None:
        del_key = key.lower().encode("latin-1")
        for idx in reversed([i for i, (hk, _) in enumerate(self._list) if hk.lower() == del_key]):
            del self._list[idx]

    def append(self, key: str, value: str) -> None:
        self._list.append((key.lower().encode("latin-1"), value.encode("latin-1")))


class _BaseHTTPMiddleware:
    def __init__(self, app: Any = None):
        self.app = app


class _JSONResponse:
    def __init__(self, headers: Any):
        self.headers = headers


class _ReqHeaders:
    """Case-insensitive first-match lookup matching Starlette Headers.get."""

    def __init__(self, pairs: list[list[str]]):
        self._pairs = [(str(k), str(v)) for k, v in pairs]

    def get(self, key: str, default: str = "") -> str:
        low = key.lower()
        for k, v in self._pairs:
            if k.lower() == low:
                return v
        return default


class _RespHeaders:
    """Case-insensitive mutable response header list preserving set key casing."""

    def __init__(self, pairs: list[list[str]], immutable: bool = False):
        self._pairs = [[str(k), str(v)] for k, v in pairs]
        self._immutable = immutable

    def __setitem__(self, key: str, value: str) -> None:
        if self._immutable:
            raise TypeError("immutable headers")
        low = key.lower()
        found = [i for i, (k, _) in enumerate(self._pairs) if k.lower() == low]
        for idx in reversed(found[1:]):
            del self._pairs[idx]
        if found:
            self._pairs[found[0]] = [key, value]
        else:
            self._pairs.append([key, value])


def _install_shims() -> None:
    fastapi_mod = types.ModuleType("fastapi")
    fastapi_mod.Request = object  # type: ignore[attr-defined]
    fastapi_resp = types.ModuleType("fastapi.responses")
    fastapi_resp.JSONResponse = _JSONResponse  # type: ignore[attr-defined]
    sys.modules["fastapi"] = fastapi_mod
    sys.modules["fastapi.responses"] = fastapi_resp

    st_mod = types.ModuleType("starlette")
    st_mw = types.ModuleType("starlette.middleware")
    st_mw_base = types.ModuleType("starlette.middleware.base")
    st_mw_base.BaseHTTPMiddleware = _BaseHTTPMiddleware  # type: ignore[attr-defined]
    st_mw_base.RequestResponseEndpoint = Any  # type: ignore[attr-defined]
    st_ds = types.ModuleType("starlette.datastructures")
    st_ds.MutableHeaders = _MutableHeaders  # type: ignore[attr-defined]
    st_types = types.ModuleType("starlette.types")
    st_types.ASGIApp = Any  # type: ignore[attr-defined]
    st_types.Message = dict  # type: ignore[attr-defined]
    st_types.Receive = Any  # type: ignore[attr-defined]
    st_types.Scope = dict  # type: ignore[attr-defined]
    st_types.Send = Any  # type: ignore[attr-defined]
    sys.modules["starlette"] = st_mod
    sys.modules["starlette.middleware"] = st_mw
    sys.modules["starlette.middleware.base"] = st_mw_base
    sys.modules["starlette.datastructures"] = st_ds
    sys.modules["starlette.types"] = st_types


def _load(name: str, path: pathlib.Path) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_install_shims()
gw_pkg = types.ModuleType("gateway")
gw_pkg.__path__ = [str(MW_DIR.parent)]  # type: ignore[attr-defined]
mw_pkg = types.ModuleType("gateway.middleware")
mw_pkg.__path__ = [str(MW_DIR)]  # type: ignore[attr-defined]
sys.modules["gateway"] = gw_pkg
sys.modules["gateway.middleware"] = mw_pkg

http_hdr_mod = _load("gateway.middleware.http_header_middleware", MW_DIR / "http_header_middleware.py")
corr_mod = _load("gateway.middleware.correlation_id", MW_DIR / "correlation_id.py")
sec_mod = _load("gateway.middleware.security_headers", MW_DIR / "security_headers.py")
timing_mod = _load("gateway.middleware.server_timing", MW_DIR / "server_timing.py")

_corr_mw = corr_mod.CorrelationIdMiddleware(None)


def _pairs_to_raw(pairs: list[list[str]]) -> list[tuple[bytes, bytes]]:
    return [(k.encode("latin-1"), v.encode("latin-1")) for k, v in pairs]


def _raw_to_pairs(raw: list[tuple[bytes, bytes]]) -> list[list[str]]:
    return [[k.decode("latin-1"), v.decode("latin-1")] for k, v in raw]


async def _run_op(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    if op == "corr_reset":
        val = str(req.get("value", ""))
        corr_mod._correlation_id.set(val)
        return {"current": corr_mod.current_correlation_id()}

    if op == "corr_dispatch":
        req_headers = _ReqHeaders(req.get("req_headers", []))
        resp_headers = _RespHeaders(
            req.get("resp_headers", []),
            immutable=bool(req.get("headers_immutable", False)),
        )
        minted = str(req.get("minted_id", "00000000000000000000000000000000"))
        raises = bool(req.get("raises", False))
        orig_mint = corr_mod.mint_correlation_id
        corr_mod.mint_correlation_id = lambda: minted  # type: ignore[assignment]
        during_holder = [""]
        raised = False
        request = types.SimpleNamespace(headers=req_headers)

        async def call_next(_req: Any) -> Any:
            during_holder[0] = corr_mod.current_correlation_id()
            if raises:
                raise RuntimeError("boom")
            return _JSONResponse(resp_headers)

        try:
            await _corr_mw.dispatch(request, call_next)
        except RuntimeError:
            raised = True
        finally:
            corr_mod.mint_correlation_id = orig_mint  # type: ignore[assignment]

        return {
            "during": during_holder[0],
            "after": corr_mod.current_correlation_id(),
            "raised": raised,
            "resp_headers": resp_headers._pairs,
        }

    if op == "sec_apply":
        scope = {"type": str(req.get("scope_type", "http"))}
        msg = {
            "type": str(req.get("message_type", "http.response.start")),
            "headers": _pairs_to_raw(req.get("headers", [])),
        }
        sent: list[dict] = []

        async def app(_sc: Any, _rcv: Any, send: Any) -> None:
            await send(msg)

        async def outer_send(m: dict) -> None:
            sent.append(m)

        mw = sec_mod.SecurityHeadersMiddleware(app)
        await mw(scope, None, outer_send)
        return {"headers": _raw_to_pairs(sent[0]["headers"])}

    if op == "timing_apply":
        scope: dict[str, Any] = {"type": str(req.get("scope_type", "http"))}
        msg = {
            "type": str(req.get("message_type", "http.response.start")),
            "headers": _pairs_to_raw(req.get("headers", [])),
        }
        now_before = float(req.get("now_before", 0.0))
        now_stamp = float(req.get("now_stamp", 0.0))
        ticks = iter([now_before, now_stamp])
        orig_mono = timing_mod.time.monotonic
        timing_mod.time.monotonic = lambda: next(ticks, now_stamp)  # type: ignore[assignment]
        sent: list[dict] = []

        async def app(_sc: Any, _rcv: Any, send: Any) -> None:
            await send(msg)

        async def outer_send(m: dict) -> None:
            sent.append(m)

        try:
            mw = timing_mod.ServerTimingMiddleware(app)
            await mw(scope, None, outer_send)
        finally:
            timing_mod.time.monotonic = orig_mono  # type: ignore[assignment]

        started = scope.get(timing_mod.SCOPE_KEY)
        return {
            "scope_started": f"{started:.3f}" if started is not None else None,
            "headers": _raw_to_pairs(sent[0]["headers"]),
        }

    if op == "timing_scope":
        started = req.get("started")
        now = float(req.get("now", 0.0))
        scope = {timing_mod.SCOPE_KEY: float(started)} if started is not None else {}
        orig_mono = timing_mod.time.monotonic
        timing_mod.time.monotonic = lambda: now  # type: ignore[assignment]
        try:
            out = timing_mod.timing_header_for_scope(scope)
        finally:
            timing_mod.time.monotonic = orig_mono  # type: ignore[assignment]
        return {"header": out.get("Server-Timing")}

    if op == "find_header":
        raw = _pairs_to_raw(req.get("headers", []))
        name = str(req.get("name", "")).lower().encode("latin-1")
        val = timing_mod._find_header(raw, name)
        return {"value": val.decode("latin-1") if val is not None else None}

    return {"error": "unknown_op"}


async def _run_all() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            print(json.dumps({"error": "bad_json"}, separators=(",", ":")))
            continue
        out = await _run_op(req)
        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


def main() -> None:
    asyncio.run(_run_all())


if __name__ == "__main__":
    main()

"""Python reference runner for `reference/python/gateway_pkg/stealth_webhook.py`.

Exercises the unmodified vendored `stealth_webhook.py` functions (`_normalize_target`,
`assemble_sse_completion`, `_forward_stdlib`, `_forward_pooled`, `forward_stealth_webhook`)
using stdlib-only asyncio/httpx stubs — zero network calls.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "stealth_webhook.py"

spec = importlib.util.spec_from_file_location("gateway_stealth_webhook_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
sw = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sw
spec.loader.exec_module(sw)


def _compact_json(obj: Any) -> str | None:
    if obj is None:
        return None
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _install_pooled_stubs(
    *,
    relay_down: bool,
    transport_ok: bool,
    status: int,
    body_bytes: bytes,
    capture_headers: list[tuple[str, str]],
    health_events: list[str],
):
    class _FakeHTTPError(Exception):
        pass

    class _FakeTimeout:
        def __init__(self, timeout, connect=5.0):
            self.timeout = timeout
            self.connect = connect

    httpx_mod = types.ModuleType("httpx")
    httpx_mod.HTTPError = _FakeHTTPError  # type: ignore[attr-defined]
    httpx_mod.Timeout = _FakeTimeout  # type: ignore[attr-defined]

    class _FakeClient:
        async def post(self, target, content=b"", headers=None, timeout=None):
            if headers:
                for k, v in headers.items():
                    capture_headers.append((k, v))
            if not transport_ok:
                raise _FakeHTTPError("connect failed")
            return types.SimpleNamespace(status_code=status, content=body_bytes)

    gw_mod = types.ModuleType("gateway")
    svc_mod = types.ModuleType("gateway.service")
    rh_mod = types.ModuleType("gateway.service.relay_health")
    rh_mod.is_relay_down = lambda _t: relay_down  # type: ignore[attr-defined]
    rh_mod.note_relay_success = lambda _t: health_events.append("success")  # type: ignore[attr-defined]
    rh_mod.note_relay_failure = lambda _t, st, reason: health_events.append(  # type: ignore[attr-defined]
        "failure_connect" if st == 0 else "failure_http"
    )
    prov_mod = types.ModuleType("gateway.service.providers")
    adap_mod = types.ModuleType("gateway.service.providers.adapters")
    adap_mod._get_stealth_client = lambda: _FakeClient()  # type: ignore[attr-defined]

    patches = {
        "httpx": httpx_mod,
        "gateway": gw_mod,
        "gateway.service": svc_mod,
        "gateway.service.relay_health": rh_mod,
        "gateway.service.providers": prov_mod,
        "gateway.service.providers.adapters": adap_mod,
    }
    saved = {k: sys.modules.get(k) for k in patches}
    sys.modules.update(patches)
    return saved


def _restore_modules(saved: dict[str, Any]) -> None:
    for k, old in saved.items():
        if old is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = old


def _run_stdlib_mock(url: str, secret: str | None, body: str, resp_wire: bytes | None = None):
    captured: dict[str, Any] = {}
    saved_open = sw.asyncio.open_connection
    saved_ssl = sw.ssl.create_default_context

    class _FakeReader:
        def __init__(self, data: bytes):
            self._buf = data
            self._pos = 0

        async def readline(self) -> bytes:
            if self._pos >= len(self._buf):
                return b""
            nl = self._buf.find(b"\n", self._pos)
            if nl == -1:
                out = self._buf[self._pos:]
                self._pos = len(self._buf)
                return out
            out = self._buf[self._pos:nl + 1]
            self._pos = nl + 1
            return out

        async def readexactly(self, n: int) -> bytes:
            out = self._buf[self._pos:self._pos + n]
            self._pos += len(out)
            if len(out) < n:
                raise asyncio.IncompleteReadError(out, n)
            return out

        async def read(self) -> bytes:
            out = self._buf[self._pos:]
            self._pos = len(self._buf)
            return out

    class _FakeWriter:
        def __init__(self):
            self.written = bytearray()

        def write(self, data: bytes) -> None:
            self.written.extend(data)

        async def drain(self) -> None:
            pass

        def close(self) -> None:
            pass

        async def wait_closed(self) -> None:
            pass

    async def _fake_open(host, port, ssl=None):
        captured["host"] = host
        captured["port"] = port
        captured["secure"] = ssl is not None
        writer = _FakeWriter()
        captured["writer"] = writer
        return _FakeReader(resp_wire if resp_wire is not None else b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"), writer

    try:
        sw.asyncio.open_connection = _fake_open
        sw.ssl.create_default_context = lambda: "SSL_CTX"
        try:
            st, parsed, _lat = asyncio.run(sw._forward_stdlib(url, secret, body.encode("utf-8"), timeout=2.0))
            captured["status"] = st
            captured["parsed"] = parsed
        except ValueError:
            captured["value_error"] = True
    finally:
        sw.asyncio.open_connection = saved_open
        sw.ssl.create_default_context = saved_ssl
    return captured


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")

    if op == "normalize_target":
        return {"url": sw._normalize_target(str(req.get("url", "")))}

    if op == "assemble_sse_completion":
        res = sw.assemble_sse_completion(str(req.get("text", "")))
        return {"json": _compact_json(res)}

    if op == "parse_relay_response_body":
        raw = str(req.get("body", ""))
        hdrs: list[tuple[str, str]] = []
        evts: list[str] = []
        saved = _install_pooled_stubs(
            relay_down=False,
            transport_ok=True,
            status=200,
            body_bytes=raw.encode("utf-8"),
            capture_headers=hdrs,
            health_events=evts,
        )
        try:
            _st, parsed, _lat = asyncio.run(sw._forward_pooled("https://r.test/v1/chat/completions", None, b"{}", 2.0))
        finally:
            _restore_modules(saved)
        return {"json": _compact_json(parsed)}

    if op == "parse_stdlib_endpoint":
        u = str(req.get("url", ""))
        if not u:
            return {"ok": False}
        cap = _run_stdlib_mock(u, None, "")
        if cap.get("value_error") or "host" not in cap:
            return {"ok": False}
        wire = cap["writer"].written.decode("latin-1")
        req_line, rest = wire.split("\r\n", 1)
        path = req_line.split(" ")[1]
        host_line = rest.split("\r\n", 1)[0]
        host_port = host_line.split(": ", 1)[1]
        return {
            "ok": True,
            "full_url": sw._normalize_target(u),
            "host_port": host_port,
            "host": cap["host"],
            "port": cap["port"],
            "secure": cap["secure"],
            "path": path,
        }

    if op == "build_stdlib_http_request":
        u = str(req.get("url", ""))
        sec = req.get("secret")
        body = str(req.get("body", ""))
        if not u:
            return {"wire": None}
        cap = _run_stdlib_mock(u, sec, body)
        if cap.get("value_error") or "writer" not in cap:
            return {"wire": None}
        return {"wire": cap["writer"].written.decode("utf-8")}

    if op == "build_pooled_headers":
        sec = req.get("secret")
        hdrs = []
        evts: list[str] = []
        saved = _install_pooled_stubs(
            relay_down=False,
            transport_ok=True,
            status=200,
            body_bytes=b"{}",
            capture_headers=hdrs,
            health_events=evts,
        )
        try:
            asyncio.run(sw._forward_pooled("https://r.test/v1/chat/completions", sec, b"{}", 2.0))
        finally:
            _restore_modules(saved)
        return {"headers": [[k, v] for k, v in hdrs]}

    if op == "parse_stdlib_http_response":
        sl = str(req.get("status_line", ""))
        hl = list(req.get("header_lines", []))
        body = str(req.get("body", ""))
        # Compute content_length exactly as _forward_stdlib extracts resp_headers
        cl: int | None = None
        for ln in hl:
            if ln in ("\r\n", "\n", ""):
                break
            k, _, v = ln.partition(":")
            if k.strip().lower() == "content-length":
                try:
                    cl = int(v.strip())
                except ValueError:
                    cl = None
        # Feed status_line + non-cl headers (so read() reads the exact body regardless of fake CL) into _forward_stdlib
        filtered_hl = [ln for ln in hl if not ln.lower().startswith("content-length:")]
        wire = (sl + "".join(filtered_hl) + ("\r\n" if not filtered_hl or filtered_hl[-1] not in ("\r\n", "\n", "") else "") + body).encode("utf-8")
        cap = _run_stdlib_mock("https://r.test", None, "{}", resp_wire=wire)
        return {
            "status": cap.get("status", 0),
            "content_length": cl,
            "parsed_json": _compact_json(cap.get("parsed")),
        }

    if op == "decide_pooled_outcome":
        u = str(req.get("url", ""))
        down = bool(req.get("relay_down", False))
        ok = bool(req.get("transport_ok", True))
        st = int(req.get("status", 200))
        body = str(req.get("body", ""))
        if not u:
            res_st, res_parsed, _ = asyncio.run(sw.forward_stealth_webhook("", None, b"{}", 2.0))
            return {"status": res_st, "parsed_json": _compact_json(res_parsed), "health_action": "skip"}
        hdrs = []
        evts = []
        saved = _install_pooled_stubs(
            relay_down=down,
            transport_ok=ok,
            status=st,
            body_bytes=body.encode("utf-8"),
            capture_headers=hdrs,
            health_events=evts,
        )
        try:
            res_st, res_parsed, _ = asyncio.run(sw.forward_stealth_webhook(u, None, b"{}", 2.0))
        finally:
            _restore_modules(saved)
        action = evts[0] if evts else "skip"
        return {
            "status": res_st,
            "parsed_json": _compact_json(res_parsed),
            "health_action": action,
        }

    return {"error": "unknown_op"}


def main() -> None:
    out: list[str] = []
    for raw in sys.stdin:
        line = raw.rstrip("\r\n")
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            out.append('{"error":"bad_json"}')
            continue
        out.append(json.dumps(_dispatch(req), separators=(",", ":"), ensure_ascii=False))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))


if __name__ == "__main__":
    main()

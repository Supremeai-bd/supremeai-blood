"""Python reference runner for `reference/python/gateway_pkg/metrics_exporter.py`.

Forces the pure stdlib fallback path (`prometheus_client` unavailable) so both sides
exercise the exact same counters, latency sums, p95 journal (including UB-075),
Prometheus exposition text (UB-076), route normalization (UB-077), and OTLP JSON
request builder (UB-078).
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "metrics_exporter.py"

# Force pure stdlib fallback path (no prometheus_client, no core.observability)
sys.modules["prometheus_client"] = None  # type: ignore[assignment]
sys.modules["core"] = None  # type: ignore[assignment]
sys.modules["core.observability"] = None  # type: ignore[assignment]
sys.modules["core.observability.metrics_registry"] = None  # type: ignore[assignment]

spec = importlib.util.spec_from_file_location("gateway_metrics_exporter_ref", str(MOD_PATH))
assert spec is not None and spec.loader is not None
me = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = me
spec.loader.exec_module(me)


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

    if op == "normalize_route_path":
        return {"path": me.normalize_route_path(str(req.get("path", "")))}

    if op == "reset":
        me.reset_for_tests()
        return {"ok": True}

    if op == "record_request":
        method = str(req.get("method", "GET"))
        path = str(req.get("path", "/"))
        status = int(req.get("status", 200))
        dur = float(req.get("duration_s", 0.0))
        me.record_request(method, path, status, dur)
        norm = me.normalize_route_path(path)
        return {"journal_len": len(me._FALLBACK_LATENCY_JOURNAL.get((method, norm), []))}

    if op == "p95_gauge_values":
        vals = me.p95_gauge_values()
        return {
            "values": [[m, p, "%.6f" % v] for (m, p), v in vals.items()]
        }

    if op == "render_metrics":
        body, ct = me.render_metrics()
        return {"body": body, "content_type": ct}

    if op == "parse_otlp_headers":
        hdrs = me._parse_otlp_headers(str(req.get("raw", "")))
        return {"headers": [[k, v] for k, v in hdrs.items()]}

    if op == "build_otlp_request":
        ep = str(req.get("endpoint", ""))
        svc = str(req.get("service_name", ""))
        env = str(req.get("env", "production"))
        hdrs_raw = str(req.get("headers", ""))
        start_ns = str(req.get("start_time_ns", "1700000000000000000"))
        now_ns = str(req.get("now_ns", "1700000060000000000"))

        captured: dict[str, Any] = {}
        saved_start = me._START_TIME_NS
        saved_time = me.time.time
        saved_urlopen = urllib.request.urlopen

        class _FakeResp:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *_a):
                return False

        def _capture_urlopen(request_obj, timeout=5.0):
            captured["url"] = request_obj.full_url
            captured["headers"] = list(request_obj.header_items())
            captured["raw_headers"] = dict(request_obj.headers)
            captured["body"] = request_obj.data.decode("utf-8")
            return _FakeResp()

        # Re-normalize body JSON compactly so both sides compare canonical compact JSON
        try:
            me._START_TIME_NS = start_ns
            # Note: int(time.time() * 1_000_000_000) has float precision loss for 19-digit ns,
            # so patch time.time with a value whose int(t * 1e9) == int(now_ns) when small,
            # OR directly inspect json.dumps after replacing timeUnixNano with exact now_ns.
            me.time.time = lambda: 1.7
            urllib.request.urlopen = _capture_urlopen
            with _with_env({
                "OTEL_EXPORTER_OTLP_ENDPOINT": ep,
                "OTEL_SERVICE_NAME": svc,
                "ENV": env,
                "OTEL_EXPORTER_OTLP_HEADERS": hdrs_raw,
            }):
                ok = me.push_otlp_metrics_once()
        finally:
            me._START_TIME_NS = saved_start
            me.time.time = saved_time
            urllib.request.urlopen = saved_urlopen

        if not ok or "url" not in captured:
            return {"present": False}

        # Preserve exact header order from `{ "Content-Type": ..., **_parse_otlp_headers(...) }`
        expected_hdrs = {"Content-Type": "application/json", **me._parse_otlp_headers(hdrs_raw)}
        body_obj = json.loads(captured["body"])
        # Replace patched timeUnixNano ("1700000000") with exact now_ns string
        for rm in body_obj.get("resourceMetrics", []):
            for sm in rm.get("scopeMetrics", []):
                for m in sm.get("metrics", []):
                    for dp in m.get("sum", {}).get("dataPoints", []):
                        dp["timeUnixNano"] = now_ns
        compact_body = json.dumps(body_obj, separators=(",", ":"), ensure_ascii=False)
        return {
            "present": True,
            "target_url": captured["url"],
            "headers": [[k, v] for k, v in expected_hdrs.items()],
            "body_json": compact_body,
        }

    if op == "should_start_background_pusher":
        py = str(req.get("pytest", ""))
        ep = str(req.get("endpoint", ""))
        already = bool(req.get("already_started", False))
        saved_started = me._OTLP_THREAD_STARTED
        saved_thread = me.threading.Thread

        class _NoopThread:
            def __init__(self, **_kw):
                pass
            def start(self):
                pass

        try:
            me._OTLP_THREAD_STARTED = already
            me.threading.Thread = _NoopThread
            with _with_env({
                "PYTEST_CURRENT_TEST": py if py else None,
                "OTEL_EXPORTER_OTLP_ENDPOINT": ep,
            }):
                res = me.start_otlp_metrics_background_pusher()
            return {"start": bool(res)}
        finally:
            me._OTLP_THREAD_STARTED = saved_started
            me.threading.Thread = saved_thread

    return {"error": "unknown_op"}


def main() -> None:
    me.reset_for_tests()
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

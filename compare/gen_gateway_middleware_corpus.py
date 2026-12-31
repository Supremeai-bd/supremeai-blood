#!/usr/bin/env python3
"""Deterministic corpus generator for M21 `gateway_middleware` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "gateway_middleware.txt"


def emit(rows: list[dict], obj: dict) -> None:
    rows.append(obj)


def main() -> None:
    rows: list[dict] = []

    # 1. CorrelationIdMiddleware: header selection, precedence, bounds, UB-113 exception leak
    emit(rows, {"op": "corr_reset", "value": ""})
    # Inbound X-Correlation-ID valid (exact 8 chars, exact 128 chars, special allowed chars)
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "abcd1234"]], "minted_id": "mint-0001"})
    emit(rows, {"op": "corr_dispatch", "req_headers": [["x-correlation-id", "  aB0_-.:" + "x" * 121 + "  "]], "minted_id": "mint-0002"})
    # Too short (7) or too long (129) or unsafe chars -> fallback to X-Request-ID or minted
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "1234567"], ["X-Request-ID", "req_valid_01"]], "minted_id": "mint-0003"})
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "a" * 129], ["X-Request-ID", "fallback:id.9"]], "minted_id": "mint-0004"})
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "bad space id"], ["X-Request-ID", "bad/slash/id"]], "minted_id": "mint-0005"})
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "bad;semicolon"], ["X-Request-ID", "   "]], "minted_id": "mint-0006"})
    emit(rows, {"op": "corr_dispatch", "req_headers": [], "minted_id": "deadbeef" * 4})
    # Precedence: X-Correlation-ID beats X-Request-ID
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Request-ID", "req-88888888"], ["X-Correlation-ID", "cor-99999999"]], "minted_id": "mint-0007"})
    # Duplicate inbound X-Correlation-ID: first wins even if invalid (no second scan)
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "short"], ["X-Correlation-ID", "valid-second-1"], ["X-Request-ID", "req-valid-2"]], "minted_id": "mint-0008"})
    # Existing response headers overwritten with SET semantics
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "new-cid-1234"]], "resp_headers": [["Content-Type", "application/json"], ["x-correlation-id", "old-cid"], ["X-Correlation-ID", "old-cid-2"]], "minted_id": "mint-0009"})
    # Immutable response headers silently skipped
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "imm-cid-1234"]], "resp_headers": [["X-Other", "1"]], "headers_immutable": True, "minted_id": "mint-0010"})
    # Prior context preserved across normal dispatch
    emit(rows, {"op": "corr_reset", "value": "outer-ctx-0001"})
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "inner-ctx-0002"]], "minted_id": "mint-0011"})
    # UB-113: call_next raises -> finally: pass leaks cid into ContextVar!
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "leaked-err-0003"]], "raises": True, "minted_id": "mint-0012"})
    # Next normal request sees leaked value as `prev` and restores back to leaked value!
    emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", "after-leak-0004"]], "minted_id": "mint-0013"})
    emit(rows, {"op": "corr_reset", "value": ""})
    # Non-ASCII / control chars rejected
    for bad in ["বাংলা-id-1234", "abc\t123456", "abc!123456", "abc@123456", "abc/123456", "1234567"]:
        emit(rows, {"op": "corr_dispatch", "req_headers": [["X-Correlation-ID", bad]], "minted_id": "mint-safe-01"})

    # 2. SecurityHeadersMiddleware + HttpHeaderMiddleware
    # Non-HTTP scopes / non-start messages untouched
    for sc, mt in [
        ("websocket", "http.response.start"),
        ("lifespan", "http.response.start"),
        ("http", "http.response.body"),
        ("http", "http.response.trailers"),
    ]:
        emit(rows, {"op": "sec_apply", "scope_type": sc, "message_type": mt, "headers": [["content-type", "application/json"]]})
    # Empty headers -> all 6 baseline headers stamped (enforcing CSP)
    emit(rows, {"op": "sec_apply", "headers": []})
    # JSON response -> enforcing CSP
    emit(rows, {"op": "sec_apply", "headers": [["content-type", "application/json; charset=utf-8"], ["x-custom", "ok"]]})
    # HTML response -> CSP downgraded to Content-Security-Policy-Report-Only
    emit(rows, {"op": "sec_apply", "headers": [["Content-Type", "text/html; charset=utf-8"]]})
    emit(rows, {"op": "sec_apply", "headers": [["content-type", "text/html"]]})
    # UB-114(a): uppercase TEXT/HTML NOT recognized -> stays enforcing CSP!
    emit(rows, {"op": "sec_apply", "headers": [["content-type", "TEXT/HTML; charset=utf-8"]]})
    emit(rows, {"op": "sec_apply", "headers": [["content-type", "Text/Html"]]})
    # Weak route headers overwritten with SET semantics (duplicates collapsed)
    emit(rows, {"op": "sec_apply", "headers": [
        ["X-Frame-Options", "ALLOWALL"],
        ["x-frame-options", "SAMEORIGIN"],
        ["X-Content-Type-Options", "weak"],
        ["Strict-Transport-Security", "max-age=0"],
        ["Content-Security-Policy", "default-src *"],
        ["content-security-policy", "script-src 'unsafe-inline'"],
        ["Referrer-Policy", "unsafe-url"],
        ["Permissions-Policy", "geolocation=*"],
        ["x-keep", "yes"],
    ]})
    # UB-114(b): pre-existing Report-Only CSP on JSON response stays alongside enforcing CSP!
    emit(rows, {"op": "sec_apply", "headers": [
        ["content-type", "application/json"],
        ["Content-Security-Policy-Report-Only", "default-src 'self'"],
    ]})
    # Pre-existing Report-Only CSP on text/html gets replaced cleanly
    emit(rows, {"op": "sec_apply", "headers": [
        ["content-type", "text/html"],
        ["Content-Security-Policy-Report-Only", "old-policy"],
        ["content-security-policy-report-only", "old-policy-2"],
    ]})
    # Duplicate content-type: first wins
    emit(rows, {"op": "sec_apply", "headers": [
        ["content-type", "text/html"],
        ["content-type", "application/json"],
    ]})
    emit(rows, {"op": "sec_apply", "headers": [
        ["content-type", "application/json"],
        ["content-type", "text/html"],
    ]})

    # 3. ServerTimingMiddleware + timing_header_for_scope + _find_header
    # Non-HTTP scopes untouched, scope_started = None
    emit(rows, {"op": "timing_apply", "scope_type": "websocket", "message_type": "http.response.start", "headers": [], "now_before": 10.0, "now_stamp": 11.0})
    emit(rows, {"op": "timing_apply", "scope_type": "lifespan", "message_type": "http.response.start", "headers": [], "now_before": 10.0, "now_stamp": 11.0})
    # HTTP non-start message records scope_started but does not stamp headers
    emit(rows, {"op": "timing_apply", "scope_type": "http", "message_type": "http.response.body", "headers": [["x-a", "1"]], "now_before": 12.345, "now_stamp": 13.0})
    # Normal stamp with various durations & ties-to-even decimals
    for nb, ns in [
        (100.0, 100.0),
        (100.0, 100.00125),
        (100.0, 100.00135),
        (100.0, 100.0155),
        (100.0, 100.0165),
        (100.0, 101.23456),
        (50.0, 50.00004),
        (50.0, 50.00006),
        (10.0, 9.995),
    ]:
        emit(rows, {"op": "timing_apply", "headers": [["content-type", "application/json"]], "now_before": nb, "now_stamp": ns})
    # Preserves existing Server-Timing (any casing, even empty value!)
    for hk, hv in [
        ("Server-Timing", "auth;dur=1.2, total;dur=4.5"),
        ("server-timing", "x"),
        ("SERVER-TIMING", ""),
    ]:
        emit(rows, {"op": "timing_apply", "headers": [[hk, hv]], "now_before": 1.0, "now_stamp": 2.0})

    # timing_header_for_scope
    emit(rows, {"op": "timing_scope", "started": None, "now": 10.0})
    for st, nw in [(0.0, 0.0), (10.0, 10.25), (10.0, 10.00015), (10.0, 10.00025), (5.5, 8.1234)]:
        emit(rows, {"op": "timing_scope", "started": st, "now": nw})

    # _find_header
    for hdrs, name in [
        ([], "server-timing"),
        ([["Server-Timing", "total;dur=1.0"]], "server-timing"),
        ([["server-timing", "x"]], "server-timing"),
        ([["content-type", "text/plain"]], "server-timing"),
        ([["X-A", "first"], ["x-a", "second"]], "X-A"),
    ]:
        emit(rows, {"op": "find_header", "headers": hdrs, "name": name})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

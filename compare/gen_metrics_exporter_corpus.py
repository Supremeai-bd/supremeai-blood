"""Deterministic corpus generator for `metrics_exporter` parity."""

from __future__ import annotations

import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "metrics_exporter.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. normalize_route_path exhaustive coverage (UUID, resource IDs, hex hashes, numeric, query, UB-077)
    paths = [
        "",
        "/",
        "?a=1",
        "?only=query&b=2",
        "/v1/chat/completions",
        "/v1/chat/completions?stream=true&user=123",
        "/v1/users/550e8400-e29b-41d4-a716-446655440000",
        "/v1/users/550e8400-E29B-41D4-A716-446655440000/items",
        "/v1/550e8400-e29b-41d4-a716-446655440000/550e8400-e29b-41d4-a716-446655440001",
        "/v1/not-a-uuid-550e8400-e29b-41d4-a716-44665544000g",
        "/v1/usr_12345",
        "/v1/USR_ABC-def_99/detail",
        "/v1/user_alice/sess_s1/task_t-2",
        "/v1/session_abc/key_sk-1/chatcmpl_999/msg_m1/req_r2",
        "/v1/usr_/empty_suffix",
        "/v1/myusr_123/not_prefix",
        "/v1/usr_abc.dot/not_end",
        "/v1/blob/0123456789abcdef",
        "/v1/blob/0123456789ABCDEF0123456789abcdef/meta",
        "/v1/blob/0123456789abcde",  # 15 hex chars -> untouched
        "/v1/blob/deadbeef_0123456789abcdef",  # underscore breaks \b
        "/v1/blob/prefix-0123456789abcdef-suffix",  # hyphens are non-word boundaries -> replaced!
        "/v1/orders/0",
        "/v1/orders/12345/items/67890",
        "/v1/orders/123/456/789/",
        "/v1/v2/items/42a/99",
        "/12345",
        "/12345/67890",
        "/v1/a\"b/c\\d",  # UB-076 label chars
        "/v1/users/999/sessions/sess_xyz-1/deadbeefcafebabe/550e8400-e29b-41d4-a716-446655440000?x=1",
    ]
    for p in paths:
        ops.append({"op": "normalize_route_path", "path": p})

    # 2. parse_otlp_headers edge cases (UB-078)
    for raw in [
        "",
        "   ",
        "Authorization=Basic abc123==",
        "A=1, B=2, C=3",
        " A = 1 , , B = 2 = 3 , =empty_key , no_equals , A = override ",
        "Content-Type=text/plain, X-Tenant=acme",
        "k1=, k2=v2",
        "===, k=v",
        "X-Header=val with spaces, Y=1",
        "dup=1, mid=2, dup=3, last=4",
    ]:
        ops.append({"op": "parse_otlp_headers", "raw": raw})

    # 3. should_start_background_pusher matrix (UB-078)
    for py in ["", "tests/test_metrics.py::test_ok"]:
        for ep in ["", "   ", "https://otlp.grafana.net/otlp"]:
            for started in [False, True]:
                ops.append({"op": "should_start_background_pusher", "pytest": py, "endpoint": ep, "already_started": started})

    # 4. Empty state render & OTLP skip
    ops.append({"op": "reset"})
    ops.append({"op": "p95_gauge_values"})
    ops.append({"op": "render_metrics"})
    ops.append({"op": "build_otlp_request", "endpoint": "", "service_name": "gw", "env": "prod", "headers": ""})
    ops.append({"op": "build_otlp_request", "endpoint": "https://otlp.example", "service_name": "gw", "env": "prod", "headers": ""})

    # 5. UB-075 double journal recording + UB-076 label injection + OTLP payload shaping
    ops.append({"op": "record_request", "method": "GET", "path": "/v1/models", "status": 200, "duration_s": 0.0125})
    ops.append({"op": "record_request", "method": "GET", "path": "/v1/models", "status": 200, "duration_s": 0.25})
    ops.append({"op": "record_request", "method": "GET", "path": "/v1/models", "status": 500, "duration_s": 1.5})
    ops.append({"op": "record_request", "method": "POST", "path": "/v1/users/42/chat/550e8400-e29b-41d4-a716-446655440000", "status": 201, "duration_s": 0.375})
    ops.append({"op": "record_request", "method": "GET", "path": "/v1/a\"b", "status": 400, "duration_s": 0.05})
    ops.append({"op": "p95_gauge_values"})
    ops.append({"op": "render_metrics"})
    ops.append({
        "op": "build_otlp_request",
        "endpoint": "https://otlp.grafana.net/otlp///",
        "service_name": "",
        "env": "production",
        "headers": "Authorization=Basic dGVzdA==",
        "start_time_ns": "1700000000000000000",
        "now_ns": "1700000060000000000",
    })
    ops.append({
        "op": "build_otlp_request",
        "endpoint": "https://otlp.grafana.net/otlp/v1/metrics",
        "service_name": "  custom-gw  ",
        "env": "staging",
        "headers": "Content-Type=application/x-custom, X-Org=42",
        "start_time_ns": "100",
        "now_ns": "200",
    })

    # 6. Multi-route stateful workload with randomized durations (exact IEEE-754 decimals avoiding half-ULP ambiguity)
    ops.append({"op": "reset"})
    rng = random.Random(2026123102)
    methods = ["GET", "POST", "PUT", "DELETE"]
    sample_paths = [
        "/v1/chat/completions",
        "/v1/models",
        "/v1/users/12345/memory",
        "/v1/users/98765/memory",
        "/v1/sessions/sess_alpha-1",
        "/v1/sessions/sess_beta-2",
        "/v1/items/550e8400-e29b-41d4-a716-446655440000",
        "/v1/blob/0123456789abcdef0123456789abcdef",
        "/health",
        "?q=1",
        "",
    ]
    statuses = [200, 201, 400, 401, 404, 429, 500, 503]
    # Use clean binary-friendly durations (1/8, 1/4, 1/16, 1/32, 1/64, 1/128, etc.) so cumulative f64 sums are exact
    durs = [0.0, 0.015625, 0.03125, 0.0625, 0.125, 0.25, 0.375, 0.5, 0.75, 1.0, 1.25, 2.5, 5.0]
    for step in range(260):
        if step == 130:
            ops.append({"op": "render_metrics"})
            ops.append({"op": "p95_gauge_values"})
            ops.append({
                "op": "build_otlp_request",
                "endpoint": "https://otlp.local",
                "service_name": "supremeai-api",
                "env": "production",
                "headers": "X-Key=abc",
                "start_time_ns": "1000",
                "now_ns": "2000",
            })
            ops.append({"op": "reset"})
            continue
        ops.append({
            "op": "record_request",
            "method": rng.choice(methods),
            "path": rng.choice(sample_paths),
            "status": rng.choice(statuses),
            "duration_s": rng.choice(durs),
        })
        if step % 29 == 0:
            ops.append({"op": "p95_gauge_values"})
        if step % 53 == 0:
            ops.append({"op": "render_metrics"})

    ops.append({"op": "p95_gauge_values"})
    ops.append({"op": "render_metrics"})
    ops.append({
        "op": "build_otlp_request",
        "endpoint": "https://otlp.local/v1/metrics",
        "service_name": "gw",
        "env": "production",
        "headers": "Authorization=Bearer tok, X-A=1",
        "start_time_ns": "5000",
        "now_ns": "6000",
    })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

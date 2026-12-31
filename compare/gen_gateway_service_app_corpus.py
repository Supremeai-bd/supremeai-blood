#!/usr/bin/env python3
"""Generate deterministic differential parity corpus for `gateway_service_app.blood`
vs unmodified `reference/python/gateway_pkg/service/{app,status_publication,release_info,cors_guard,auth_verification}.py`.

Writes one compact JSON object per line to `compare/corpus/gateway_service_app.txt`
(no blank lines, no comments — matching `compare/run_parity.sh` line-count contract).
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

CORPUS_PATH = pathlib.Path(__file__).resolve().parent / "corpus" / "gateway_service_app.txt"


def build_ops() -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []

    def add(obj: dict[str, Any]) -> None:
        ops.append(obj)

    # ------------------------------------------------------------------
    # 1. parse_cors_origins (18 ops)
    # ------------------------------------------------------------------
    for raw in [
        "",
        "   \t\n  ",
        "https://a.example",
        "  https://a.example , https://b.example  ",
        "https://a.example,, ,https://b.example,",
        "[\"https://a.example\",\"https://b.example\"]",
        "  [\"  https://a.example  \", \"\", \"   \", \"https://c.example\"]  ",
        "[\"https://only.example\", 123, null, true, {}, []]",
        "[]",
        "[null, 1, false]",
        "[not valid json",
        "[not, valid, json]",
        "{\"a\": \"b\"}",
        "https://one.test,https://two.test,https://three.test",
        "  [  \"https://studio.supremeai.lat\" ] ",
        "http://localhost:3000, http://127.0.0.1:5173",
        ", , ,",
        "[\"https://unicode-\u09ac\u09be\u0982.example\"]",
    ]:
        add({"op": "parse_cors_origins", "raw": raw})

    # ------------------------------------------------------------------
    # 2. build_service_cors_config (20 ops — includes UB-067 witnesses)
    # ------------------------------------------------------------------
    cors_cases = [
        # UB-067: duplicate literal when registry returns studio.supremeai.lat and CORS_ORIGINS empty
        ("https://studio.supremeai.lat", "production", "", "", None),
        # UB-067: deduplicated when CORS_ORIGINS non-empty
        ("https://studio.supremeai.lat", "production", "", "https://extra.example", None),
        # UB-067: STUDIO_FRONTEND_URL localhost bypasses production filter
        ("https://studio.supremeai.lat", "production", "http://localhost:4321", "", None),
        ("", "production", "", "", None),
        ("", "staging", "", "", None),
        ("https://custom-reg.example", "staging", "https://preview.example", "", None),
        ("https://custom-reg.example", "production", "https://custom-reg.example", "", None),
        ("", "development", "", "", None),
        ("", "local", "", "", None),
        ("", "dev", "", "", None),
        ("", "test", "", "", None),
        ("", "testing", "", "", None),
        ("", "  PRODUCTION  ", "", "", None),
        ("", "unknown-env", "", "", None),
        # Explicit CORS_ORIGIN_REGEX overrides
        ("", "production", "", "", r"^https://.*\.supremeai\.lat$"),
        ("", "development", "", "", ""),
        ("", "development", "", "", "   "),
        ("", "staging", "https://prev.example", "[\"https://j1.example\", \"https://j2.example\"]", r"^https://prev\.example$"),
        ("http://localhost:8080", "production", "", "", None),
        ("http://127.0.0.1:9000", "staging", "http://127.0.0.1:9001", "https://a.test, https://studio.supremeai.lat", None),
    ]
    for reg, env_name, studio, cors_env, rx in cors_cases:
        add({
            "op": "build_service_cors_config",
            "registry_frontend_origin": reg,
            "env_name": env_name,
            "studio_frontend_url": studio,
            "cors_origins": cors_env,
            "cors_origin_regex": rx,
        })

    # ------------------------------------------------------------------
    # 3. guard_cors_response_headers (20 ops — includes UB-071 witnesses)
    # ------------------------------------------------------------------
    guard_cases = [
        (False, []),
        (True, []),
        (False, [["content-type", "application/json"], ["Access-Control-Allow-Credentials", "true"]]),
        (True, [["content-type", "application/json"], ["Access-Control-Allow-Credentials", "true"]]),
        (True, [["Access-Control-Allow-Origin", "https://studio.supremeai.lat"], ["Access-Control-Allow-Credentials", "true"]]),
        (True, [["access-control-allow-origin", "*"], ["access-control-allow-credentials", "true"]]),
        (True, [["access-control-allow-origin", "   "], ["access-control-allow-credentials", "true"]]),
        (True, [["Access-Control-Allow-Origin", "https://a.test"], ["Access-Control-Allow-Origin", "*"], ["Access-Control-Allow-Credentials", "true"]]),
        (True, [["Access-Control-Allow-Origin", "https://a.test"], ["Access-Control-Allow-Origin", "https://b.test"], ["Access-Control-Allow-Credentials", "true"]]),
        (False, [["Access-Control-Allow-Origin", "https://a.test"], ["Access-Control-Allow-Credentials", "true"]]),
        # Vary header manipulation
        (True, [["Vary", "Accept-Encoding"]]),
        (True, [["vary", "Origin"]]),
        (True, [["Vary", "Accept-Encoding, Origin"]]),
        (True, [["Vary", "Accept-Encoding"], ["Vary", "User-Agent"]]),
        (True, [["Vary", "Accept-Encoding"], ["Vary", "Origin"]]),
        # UB-071: substring `"origin" in v.lower()` matches unrelated headers
        (True, [["Vary", "X-Origin-Id"]]),
        (True, [["Vary", "Sec-Fetch-Original-Policy"]]),
        (True, [["Vary", "X-Custom-Origin-Hint"], ["Access-Control-Allow-Credentials", "true"]]),
        (False, [["Vary", "Accept-Encoding"], ["Access-Control-Allow-Credentials", "true"]]),
        (True, [["X-Request-Id", "req-1"], ["Access-Control-Allow-Credentials", "true"], ["Vary", "Accept-Language"], ["Content-Length", "42"]]),
    ]
    for has_origin, hdrs in guard_cases:
        add({"op": "guard_cors_response_headers", "has_origin": has_origin, "headers": hdrs})

    # ------------------------------------------------------------------
    # 4. check_metrics_access (14 ops — includes UB-069 non-const-time gate)
    # ------------------------------------------------------------------
    for exp, sup in [
        ("", None),
        ("", ""),
        ("   ", None),
        ("   ", "anything"),
        ("secret", None),
        ("secret", ""),
        ("secret", "   "),
        ("secret", "wrong"),
        ("secret", "secret"),
        ("secret", "  secret  "),
        ("  secret  ", "secret"),
        ("Secret", "secret"),
        ("tok-123!@#", "tok-123!@#"),
        ("a", "ab"),
    ]:
        add({"op": "check_metrics_access", "expected": exp, "supplied": sup})

    # ------------------------------------------------------------------
    # 5. contract_detail (12 ops — CWE-209)
    # ------------------------------------------------------------------
    reg_allowed = [
        "Valid email address is required",
        "Password must be at least 6 characters",
        "Email already registered",
    ]
    conv_allowed = [
        "Conversation owner is required",
        "Conversation is not owned by this user",
        "Conversation access denied",
    ]
    for exc_text, allowed, fb in [
        ("Valid email address is required", reg_allowed, "Registration failed"),
        ("Password must be at least 6 characters", reg_allowed, "Registration failed"),
        ("Email already registered", reg_allowed, "Registration failed"),
        ("Valid email address is required ", reg_allowed, "Registration failed"),
        ("sqlite3.IntegrityError: UNIQUE constraint failed", reg_allowed, "Registration failed"),
        ("", reg_allowed, "Registration failed"),
        ("Conversation access denied", conv_allowed, "Forbidden"),
        ("Conversation owner is required", conv_allowed, "Forbidden"),
        ("Conversation is not owned by this user", conv_allowed, "Forbidden"),
        ("stack trace line 42", conv_allowed, "Forbidden"),
        ("anything", [], "Fallback literal"),
        ("", [""], "Non-empty fallback"),
    ]:
        add({"op": "contract_detail", "exc": exc_text, "allowed": allowed, "fallback": fb})

    # ------------------------------------------------------------------
    # 6. mask_short_host (14 ops)
    # ------------------------------------------------------------------
    for host in [
        "localhost",
        "internal",
        "a",
        "a.b",
        "ab.cd",
        "relay.example.com",
        "sub.relay.example.com",
        "stealth-prod-01.onrender.com",
        "x.y.z.w.example.org",
        "127.0.0.1",
        "10.0.0.1",
        ".leading",
        "trailing.",
        "a..b",
    ]:
        add({"op": "mask_short_host", "host": host})

    # ------------------------------------------------------------------
    # 7. stealth_dns_detail (16 ops)
    # ------------------------------------------------------------------
    for item in [
        {"kind": "unconfigured", "host": ""},
        {"kind": "resolved", "host": "relay.example.com", "addr_count": 0},
        {"kind": "resolved", "host": "relay.example.com", "addr_count": 1},
        {"kind": "resolved", "host": "sub.relay.example.com", "addr_count": 4},
        {"kind": "resolved", "host": "localhost", "addr_count": 2},
        {"kind": "resolved", "host": "a.b", "addr_count": 1},
        {"kind": "timeout", "host": "relay.example.com"},
        {"kind": "timeout", "host": "localhost"},
        {"kind": "gaierror", "host": "sub.relay.example.com", "exc_type": "gaierror"},
        {"kind": "gaierror", "host": "localhost", "exc_type": "gaierror"},
        {"kind": "gaierror", "host": "a.b", "exc_type": "CustomGaiError"},
        {"kind": "other", "host": "sub.relay.example.com", "exc_type": "OSError"},
        {"kind": "other", "host": "sub.relay.example.com", "exc_type": "RuntimeError"},
        {"kind": "other", "host": "localhost", "exc_type": "ValueError"},
        {"kind": "other", "host": "relay.internal", "exc_type": "PermissionError"},
        {"kind": "resolved", "host": "stealth-api.supremeai.lat", "addr_count": 8},
    ]:
        add({"op": "stealth_dns_detail", **item})

    # ------------------------------------------------------------------
    # 8. assert_no_operator_fields (16 ops)
    # ------------------------------------------------------------------
    all_op_fields = [
        "total_keys",
        "total_healthy_keys",
        "stealth_priority1_configured",
        "stealth_dns",
        "web_sessions_active",
        "web_session_status",
        "webhook_scout",
        "telegram_webhook_configured",
        "active_providers",
        "web_transport",
    ]
    for keys in [
        [],
        ["status", "service_name", "version", "chat_ready"],
        ["status", "service_name", "version", "chat_ready", "timestamp"],
        ["status", "chat_ready", "timestamp", "reason"],
        ["TOTAL_KEYS", "Stealth_Dns"],
        ["total_keys"],
        ["web_transport"],
        ["stealth_dns", "total_keys"],
        ["web_transport", "active_providers", "total_keys", "active_providers"],
        all_op_fields,
        list(reversed(all_op_fields)),
        ["status", "webhook_scout", "telegram_webhook_configured"],
        ["web_sessions_active", "web_session_status"],
        ["total_healthy_keys", "stealth_priority1_configured"],
        ["safe_a", "safe_b", "safe_c"],
        ["active_providers", "status", "version"],
    ]:
        add({"op": "assert_no_operator_fields", "keys": keys})

    # ------------------------------------------------------------------
    # 9. build_public_root (10 ops)
    # ------------------------------------------------------------------
    for chat_ready, ver in [
        (False, None),
        (True, None),
        (False, ""),
        (True, ""),
        (False, "2.5.19"),
        (True, "3.0.0-rc1"),
        (True, "2.0.0"),
        (False, "0.1.0"),
        (True, "dev"),
        (False, "v99"),
    ]:
        add({"op": "build_public_root", "chat_ready": chat_ready, "version": ver})

    # ------------------------------------------------------------------
    # 10. decide_readiness (24 ops — exhaustive decision matrix)
    # ------------------------------------------------------------------
    ts = "2026-12-30T12:34:56+00:00"
    for upstash in [None, True, False]:
        for has_squad in [False, True]:
            for stealth_cfg in [False, True]:
                for stealth_dns in ([None, True, False] if stealth_cfg and not has_squad and upstash is not False else [None]):
                    add({
                        "op": "decide_readiness",
                        "upstash_ok": upstash,
                        "has_squad_candidates": has_squad,
                        "stealth_configured": stealth_cfg,
                        "stealth_dns_ok": stealth_dns,
                        "timestamp": ts,
                    })

    # ------------------------------------------------------------------
    # 11. build_release_payload (20 ops — commit/service/env/build/uptime)
    # ------------------------------------------------------------------
    release_cases = [
        ([], "2026-12-30T00:00:00Z", None, None, 0.0),
        ([], "2026-12-30T00:00:00Z", None, None, -5.25),
        ([], "2026-12-30T00:00:00Z", "custom-svc", "staging", 1.2345),
        ([], "2026-12-30T00:00:00Z", "", "", 1.2355),
        ([["RENDER_GIT_COMMIT", "deadbeef"]], "2026-12-30T00:00:00Z", None, None, 10.0),
        ([["RENDER_GIT_COMMIT", "unknown"], ["GIT_COMMIT", "1111111"]], "2026-12-30T00:00:00Z", None, None, 0.0004),
        ([["RENDER_GIT_COMMIT", "UNKNOWN"], ["GIT_COMMIT", "  "], ["GITHUB_SHA", "2222222"]], "2026-12-30T00:00:00Z", None, None, 0.0006),
        ([["COMMIT_SHA", "3333333"], ["SUPREME_COMMIT_SHA", "4444444"]], "2026-12-30T00:00:00Z", None, None, 0.0015),
        ([["SUPREME_COMMIT_SHA", "  4444444  "], ["APP_COMMIT", "5555555"]], "2026-12-30T00:00:00Z", None, None, 12.3456),
        ([["APP_COMMIT", "5555555"]], "2026-12-30T00:00:00Z", None, None, 99.9999),
        ([["RENDER_GIT_COMMIT", "unknown"], ["APP_COMMIT", "Unknown"]], "2026-12-30T00:00:00Z", None, None, 3600.125),
        ([["RENDER_SERVICE_NAME", "svc-1"], ["SUPREMEAI_SERVICE_NAME", "svc-2"], ["SERVICE_NAME", "svc-3"]], "2026-12-30T00:00:00Z", None, None, 86400.0),
        ([["SUPREMEAI_SERVICE_NAME", "svc-2"], ["SERVICE_NAME", "svc-3"]], "2026-12-30T00:00:00Z", None, None, 0.1),
        ([["SERVICE_NAME", "  svc-3  "]], "2026-12-30T00:00:00Z", None, None, 0.12),
        ([["RENDER_ENV", "prod-1"], ["ENV", "prod-2"], ["SUPREMEAI_ENV", "prod-3"]], "2026-12-30T00:00:00Z", None, None, 0.123),
        ([["ENV", "staging-2"], ["SUPREMEAI_ENV", "dev-3"]], "2026-12-30T00:00:00Z", None, None, 0.1234),
        ([["SUPREMEAI_ENV", "local"]], "2026-12-30T00:00:00Z", None, None, 0.1236),
        ([["RENDER_DEPLOY_ID", "dep-1"], ["RENDER_INSTANCE_ID", "inst-2"], ["BUILD_ID", "bld-3"]], "2026-12-30T00:00:00Z", None, None, 42.5),
        ([["RENDER_INSTANCE_ID", "inst-2"], ["BUILD_ID", "bld-3"]], "2026-12-30T00:00:00Z", "override-svc", "override-env", 7.7777),
        ([["BUILD_ID", "  bld-3  "], ["RENDER_GIT_COMMIT", "  abc999  "]], "2026-12-30T00:00:00Z", None, None, -0.001),
    ]
    for env, sa, so, eo, up in release_cases:
        add({
            "op": "build_release_payload",
            "env": env,
            "started_at": sa,
            "service_opt": so,
            "env_opt": eo,
            "uptime_raw_s": up,
        })

    # ------------------------------------------------------------------
    # 12. decide_guest_trial_policy (20 ops)
    # ------------------------------------------------------------------
    for en, ttl, ok, ra, env_name in [
        ("0", "3600", True, 0.0, "production"),
        ("false", "3600", True, 0.0, "production"),
        ("FALSE", "3600", True, 0.0, "development"),
        ("  no  ", "3600", True, 0.0, "production"),
        ("No", "3600", False, 15.0, "production"),
        ("1", "3600", False, 0.0, "production"),
        ("1", "3600", False, 0.9, "production"),
        ("1", "3600", False, 12.7, "development"),
        ("true", "3600", False, 59.99, "production"),
        ("1", "3600", True, 0.0, "production"),
        ("1", "3600", True, 0.0, "  PRODUCTION  "),
        ("1", "3600", True, 0.0, "staging"),
        ("1", "3600", True, 0.0, "development"),
        ("1", "3600", True, 0.0, ""),
        ("1", "0", True, 0.0, "production"),
        ("1", "-100", True, 0.0, "production"),
        ("1", "59", True, 0.0, "production"),
        ("1", "60", True, 0.0, "production"),
        ("1", "999999", True, 0.0, "production"),
        ("1", "not-an-int", True, 0.0, "production"),
    ]:
        add({
            "op": "decide_guest_trial_policy",
            "enabled_env": en,
            "ttl_env": ttl,
            "rate_allowed": ok,
            "retry_after_s": ra,
            "env_name": env_name,
        })

    # ------------------------------------------------------------------
    # 13. env_admin_emails (12 ops)
    # ------------------------------------------------------------------
    for e1, e2, e3 in [
        ("", "", ""),
        ("  ", " , , ", " "),
        ("Admin@SupremeAI.lat", "", ""),
        ("", "b@example.com, a@example.com", ""),
        ("", "", "solo@example.com"),
        ("A@Ex.com", "a@ex.com, B@Ex.com", "b@ex.com, c@ex.com"),
        ("x@ex.com, y@ex.com", "z@ex.com", "a@ex.com"),
        ("  ONE@EX.COM ,  TWO@EX.COM ", "", "three@ex.com,one@ex.com"),
        (",,,a@b.c,,,", ",,,", ""),
        ("z@a.com", "m@a.com,a@a.com", "b@a.com"),
        ("UPPER@DOMAIN.ORG", "upper@domain.org", "Upper@Domain.Org"),
        ("u1@x.co, u2@x.co", "u3@x.co, u2@x.co", "u4@x.co"),
    ]:
        add({
            "op": "env_admin_emails",
            "admin_login_email": e1,
            "admin_emails": e2,
            "admin_email": e3,
        })

    # ------------------------------------------------------------------
    # 14. agent_tools_flags (12 ops)
    # ------------------------------------------------------------------
    for fl, url in [
        ("", ""),
        ("false", "https://core.internal"),
        ("1", "https://core.internal"),
        ("yes", "https://core.internal"),
        ("true", ""),
        ("true", "   "),
        ("true", "https://core.internal"),
        ("TRUE", "https://core.internal"),
        ("  True  ", "  https://core.internal  "),
        ("true ", "http://127.0.0.1:8000"),
        ("false", ""),
        ("0", ""),
    ]:
        add({"op": "agent_tools_flags", "flag_env": fl, "core_api_url": url})

    # ------------------------------------------------------------------
    # 15. health_candidate_urls (14 ops)
    # ------------------------------------------------------------------
    for u in [
        "https://api.onrender.com",
        "https://api.onrender.com/",
        "  https://api.onrender.com///  ",
        "https://api.onrender.com/health",
        "https://api.onrender.com/health/",
        "https://api.onrender.com/healthz",
        "https://api.onrender.com/healthz///",
        "https://api.onrender.com/live",
        "https://api.onrender.com/ready",
        "https://api.onrender.com/health/live",
        "https://api.onrender.com/health/live/",
        "https://api.onrender.com/api/v1",
        "https://api.onrender.com/myhealth",
        "https://api.onrender.com/readyz",
    ]:
        add({"op": "health_candidate_urls", "raw_url": u})

    # ------------------------------------------------------------------
    # 16. classify_health_node (18 ops)
    # ------------------------------------------------------------------
    for nid, nname, url, sc, err, lat in [
        ("api", "API Gateway", "", None, None, 0),
        ("api", "API Gateway", "   ", 200, None, 50),
        ("scraper", "Scraper Relay", "", None, None, 10),
        ("mcp", "MCP Control Tower", "", None, None, 0),
        ("core", "Primary Core Node", "", None, None, 0),
        ("worker", "Worker Node", "", None, None, 0),
        ("api", "API Gateway", "https://api.test/health", 200, None, 0),
        ("api", "API Gateway", "https://api.test/health", 200, None, 42),
        ("scraper", "Scraper Relay", "https://scr.test/health", 500, None, 120),
        ("mcp", "MCP Control Tower", "https://mcp.test/health", 502, None, 250),
        ("core", "Primary Core Node", "https://core.test/health", 503, None, 310),
        ("worker", "Worker Node", "https://wrk.test/health", 599, None, 15),
        ("api", "API Gateway", "https://api.test/health", 404, None, 18),
        ("scraper", "Scraper Relay", "https://scr.test/health", 401, None, 9),
        ("mcp", "MCP Control Tower", "https://mcp.test/health", 301, None, 7),
        ("core", "Primary Core Node", "https://core.test/health", None, "ConnectTimeout", 4000),
        ("worker", "Worker Node", "https://wrk.test/health", None, "DNS failed", 0),
        ("custom", "Custom Node", "https://custom.test/health", 600, None, 25),
    ]:
        add({
            "op": "classify_health_node",
            "id": nid,
            "name": nname,
            "url": url,
            "status_code": sc,
            "last_err": err,
            "latency_ms": lat,
        })

    # ------------------------------------------------------------------
    # 17. aggregate_fleet_health (12 ops — includes UB-068 witnesses)
    # ------------------------------------------------------------------
    slot_meta = [
        ("api", "API Gateway"),
        ("scraper", "Scraper Relay"),
        ("mcp", "MCP Control Tower"),
        ("core", "Primary Core Node"),
        ("worker", "Worker Node"),
    ]

    def mk_fleet(statuses: list[str], lats: list[int]) -> list[dict[str, Any]]:
        return [
            {"id": sid, "name": sname, "status": st, "message": "", "response_time_ms": lt}
            for (sid, sname), st, lt in zip(slot_meta, statuses, lats)
        ]

    fleet_cases = [
        mk_fleet(["healthy", "healthy", "healthy", "healthy", "healthy"], [10, 20, 30, 40, 50]),
        mk_fleet(["healthy", "healthy", "healthy", "degraded", "unknown"], [10, 15, 20, 300, 0]),
        mk_fleet(["healthy", "healthy", "healthy", "unhealthy", "unhealthy"], [5, 5, 5, 80, 90]),
        mk_fleet(["healthy", "healthy", "unhealthy", "unknown", "degraded"], [12, 14, 50, 0, 200]),
        mk_fleet(["healthy", "degraded", "unhealthy", "unknown", "unknown"], [10, 20, 30, 0, 0]),
        mk_fleet(["unhealthy", "unhealthy", "unhealthy", "unhealthy", "unhealthy"], [1, 2, 3, 4, 5]),
        mk_fleet(["unknown", "unknown", "unknown", "unknown", "unknown"], [0, 0, 0, 0, 0]),
        mk_fleet(["degraded", "degraded", "degraded", "degraded", "degraded"], [100, 100, 100, 100, 100]),
        [],
        [{"id": "a", "name": "A", "status": "healthy", "message": "", "response_time_ms": 1}],
        [
            {"id": "a", "name": "A", "status": "healthy", "message": "", "response_time_ms": 1},
            {"id": "b", "name": "B", "status": "healthy", "message": "", "response_time_ms": 2},
            {"id": "c", "name": "C", "status": "healthy", "message": "", "response_time_ms": 3},
        ],
        [
            {"id": "a", "name": "A", "status": "unhealthy", "message": "", "response_time_ms": 11},
            {"id": "b", "name": "B", "status": "unknown", "message": "", "response_time_ms": 0},
        ],
    ]
    for nodes in fleet_cases:
        add({"op": "aggregate_fleet_health", "nodes": nodes})

    # ------------------------------------------------------------------
    # 18. decide_capability_alias (28 ops — includes UB-070 witnesses)
    # ------------------------------------------------------------------
    cap_cases = [
        # Invalid JSON -> falls back to `{}`
        ("not-json", "exec-000000000001", False, None, None, None),
        ("", "exec-000000000002", False, None, None, None),
        # Non-object valid JSON -> 400
        ("[]", "exec-000000000003", False, None, None, None),
        ("123", "exec-000000000004", False, None, None, None),
        ("\"hello\"", "exec-000000000005", False, None, None, None),
        ("null", "exec-000000000006", False, None, None, None),
        ("true", "exec-000000000007", False, None, None, None),
        # UB-070: null/empty/non-string capability
        ("{}", "exec-000000000008", False, None, None, None),
        ("{\"capability\":null}", "exec-000000000009", False, None, None, None),
        ("{\"capability\":\"\"}", "exec-000000000010", False, None, None, None),
        ("{\"capability\":42}", "exec-000000000011", False, None, None, None),
        ("{\"capability\":\"code.run\"}", "exec-000000000012", False, None, None, None),
        # Prompt/conversation_id resolution & chat passthrough
        ("{\"capability\":\"web.search\",\"prompt\":\"weather\",\"conversation_id\":\"c1\"}", "exec-000000000013", False, None, None, "Sunny 25C"),
        ("{\"capability\":\"web.search\",\"payload\":{\"prompt\":\"nested\",\"conversation_id\":\"c2\"},\"prompt\":\"top\",\"conversation_id\":\"c1\"}", "exec-000000000014", False, None, None, "Nested answer"),
        ("{\"capability\":\"web.search\",\"payload\":{\"prompt\":\"\"},\"prompt\":\"fallback\"}", "exec-000000000015", False, None, None, "Fallback answer"),
        ("{\"capability\":\"web.search\",\"payload\":\"not-a-dict\",\"prompt\":\"top-p\"}", "exec-000000000016", False, None, None, "Top ok"),
        # Empty chat reply -> acknowledged fallback
        ("{\"capability\":\"doc.read\",\"prompt\":\"go\"}", "exec-000000000017", False, None, None, ""),
        # Chat failure -> executed fallback
        ("{\"capability\":\"doc.read\",\"prompt\":\"go\"}", "exec-000000000018", False, None, None, None),
        # Core relay 401/403/404 mirrored (never bypassed)
        ("{\"capability\":\"shell.exec\",\"prompt\":\"ls\"}", "exec-000000000019", True, 401, None, "should not run"),
        ("{\"capability\":\"shell.exec\",\"prompt\":\"ls\"}", "exec-000000000020", True, 403, None, "should not run"),
        ("{\"capability\":\"shell.exec\",\"prompt\":\"ls\"}", "exec-000000000021", True, 404, None, "should not run"),
        # Core relay 502/503/None falls back to chat passthrough
        ("{\"capability\":\"shell.exec\",\"prompt\":\"ls\"}", "exec-000000000022", True, 502, None, "passthrough reply"),
        ("{\"capability\":\"shell.exec\",\"prompt\":\"ls\"}", "exec-000000000023", True, 503, None, "passthrough reply"),
        ("{\"capability\":\"shell.exec\",\"prompt\":\"ls\"}", "exec-000000000024", True, None, None, "passthrough reply"),
        # Core relay 200 success (full + sparse + malformed body fallback)
        ("{\"capability\":\"browser.open\",\"prompt\":\"go\"}", "exec-000000000025", True, 200, "{\"execution_id\":\"core-1\",\"status\":\"ok\",\"capability\":\"browser.open\",\"data\":{\"response\":\"opened\"},\"verification\":{\"verified\":true}}", None),
        ("{\"capability\":\"browser.open\",\"prompt\":\"go\"}", "exec-000000000026", True, 200, "{\"data\":{\"response\":null},\"verification\":{}}", None),
        ("{\"capability\":\"browser.open\",\"prompt\":\"go\"}", "exec-000000000027", True, 200, "{\"execution_id\":\"\",\"status\":\"\",\"capability\":\"\",\"data\":\"not-dict\"}", None),
        ("{\"capability\":\"browser.open\",\"prompt\":\"go\"}", "exec-000000000028", True, 200, "invalid-json", "fallback-chat"),
    ]
    for rb, eid, ce, cs, cb, cr in cap_cases:
        add({
            "op": "decide_capability_alias",
            "raw_body": rb,
            "exec_id": eid,
            "core_relay_enabled": ce,
            "core_status": cs,
            "core_body_json": cb,
            "chat_reply": cr,
        })

    # ------------------------------------------------------------------
    # 19. extract_ui_generate_prompt (20 ops — includes UB-070 witnesses)
    # ------------------------------------------------------------------
    ui_cases = [
        ("not-json", None),
        ("", None),
        ("[]", None),
        ("42", None),
        ("null", None),
        ("\"str\"", None),
        ("{}", None),
        ("{\"prompt\":\"build card\"}", None),
        ("{\"prompt\":\"build card\"}", "v0-custom"),
        ("{\"prompt\":\"build card\"}", ""),
        # UB-070: falsy prompt falls back to messages[-1].content
        ("{\"prompt\":\"\",\"messages\":[{\"content\":\"first\"},{\"content\":\"last\"}]}", None),
        ("{\"prompt\":0,\"messages\":[{\"content\":\"from-zero\"}]}", None),
        ("{\"prompt\":false,\"messages\":[{\"content\":\"from-false\"}]}", None),
        ("{\"prompt\":null,\"messages\":[{\"content\":\"from-null\"}]}", None),
        # UB-070: truthy non-string prompt stringified
        ("{\"prompt\":123}", None),
        ("{\"prompt\":true}", None),
        # Edge cases on messages
        ("{\"messages\":[]}", None),
        ("{\"messages\":[\"not-a-dict\"]}", None),
        ("{\"messages\":[{\"role\":\"user\"}]}", None),
        ("{\"messages\":[{\"content\":null}]}", None),
    ]
    for rb, m in ui_cases:
        add({"op": "extract_ui_generate_prompt", "raw_body": rb, "v0_model_env": m})

    # ------------------------------------------------------------------
    # 20. extract_client_ip (16 ops)
    # ------------------------------------------------------------------
    for cf, xff, peer in [
        ("1.2.3.4", "9.9.9.9", "8.8.8.8"),
        ("  1.2.3.4  ", "9.9.9.9", "8.8.8.8"),
        ("", "9.9.9.9, 10.0.0.1", "8.8.8.8"),
        ("   ", "9.9.9.9, 10.0.0.1", "8.8.8.8"),
        (None, "1.1.1.1", "8.8.8.8"),
        (None, "spoofed, 2.2.2.2, 3.3.3.3", "8.8.8.8"),
        (None, "  1.1.1.1 , , 2.2.2.2 , ", "8.8.8.8"),
        (None, " , , ", "8.8.8.8"),
        (None, "", "8.8.8.8"),
        (None, None, "8.8.8.8"),
        (None, None, "127.0.0.1"),
        (None, None, ""),
        (None, None, None),
        ("2001:db8::1", None, None),
        (None, "::1, 2001:db8::2", "::1"),
        ("  ", "", None),
    ]:
        add({"op": "extract_client_ip", "cf": cf, "xff": xff, "peer": peer})

    # ------------------------------------------------------------------
    # 21. extract_token (16 ops)
    # ------------------------------------------------------------------
    for xk, ah in [
        (None, None),
        ("", None),
        ("key-1", None),
        ("key-1", "Bearer key-2"),
        ("", "Bearer key-2"),
        (None, ""),
        (None, "Bearer tok-123"),
        (None, "bearer   tok-123  "),
        (None, "BEARER tok-upper"),
        (None, "BeArEr   "),
        (None, "Bearer"),
        (None, "Basic dXNlcjpwYXNz"),
        (None, "Token abc"),
        ("  spaced-x-key  ", None),
        (None, "Bearer a b c"),
        ("", "Basic nope"),
    ]:
        add({"op": "extract_token", "x_key": xk, "auth": ah})

    # ------------------------------------------------------------------
    # 22. required_api_key_scope (28 ops)
    # ------------------------------------------------------------------
    for method, path in [
        ("POST", "/v1/chat/completions"),
        ("post", "/v1/chat/completions/"),
        ("POST", "/api/v1/chat/completions"),
        ("POST", "/chat/completions"),
        ("POST", "/api/chat/completions///"),
        ("POST", "/v1/embeddings"),
        ("POST", "/api/v1/embeddings"),
        ("POST", "/v1/moderations"),
        ("POST", "/api/v1/moderations"),
        ("POST", "/v1/images/generations"),
        ("POST", "/api/v1/images/generations"),
        ("GET", "/v1/chat/completions"),
        ("POST", "/v1/agent/chat"),
        ("POST", "/api/v1/agent/stream"),
        ("POST", "/v1/agents/run"),
        ("POST", "/api/v1/agents/tool/call"),
        ("POST", "/v1/agent"),
        ("GET", "/v1/agent/chat"),
        ("GET", "/v1/models"),
        ("get", "/api/v1/models/"),
        ("POST", "/v1/models"),
        ("GET", "/api/user/knowledge"),
        ("GET", "/api/user/knowledge/graph"),
        ("GET", "/api/v1/knowledge"),
        ("GET", "/api/v1/knowledge/briefing"),
        ("GET", "/v1/knowledge"),
        ("GET", "/v1/knowledge/123"),
        ("DELETE", "/api/user/knowledge"),
        ("GET", "/"),
        ("GET", "///"),
        ("POST", "/v1/unknown"),
    ]:
        add({"op": "required_api_key_scope", "method": method, "path": path})

    # ------------------------------------------------------------------
    # 23. session_subject_for_client (18 ops)
    # ------------------------------------------------------------------
    for cname in [
        "",
        "studio-admin",
        "admin",
        "usr-admin-primary",
        "guest",
        "api-key",
        "usr-",
        "usr-usr-0123456789ab",
        "usr-usr-abcdef012345",
        "usr-usr-0123456789AB",
        "usr-usr-0123456789a",
        "usr-usr-0123456789abc",
        "usr-usr-0123456789ag",
        "usr-550e8400-e29b-41d4-a716-446655440000",
        "usr-550E8400-E29B-41D4-A716-446655440000",
        "usr-550e8400-e29b-41d4-a716-44665544000g",
        "usr-550e8400e29b41d4a716446655440000",
        "prefix-usr-usr-0123456789ab",
    ]:
        add({"op": "session_subject_for_client", "client_name": cname})

    # ------------------------------------------------------------------
    # 24. is_guest_cost_guard_signal (16 ops)
    # ------------------------------------------------------------------
    default_hosts = ["https://studio.supremeai.lat", "https://supremeai-studio.paykaribazaronline.workers.dev"]
    for gm, org, rf, tok, hosts, vg in [
        (None, None, None, None, default_hosts, False),
        ("true", None, None, None, default_hosts, False),
        ("TRUE", None, None, None, default_hosts, False),
        ("false", None, None, None, default_hosts, False),
        (None, "https://studio.supremeai.lat", None, None, default_hosts, False),
        (None, "HTTPS://STUDIO.SUPREMEAI.LAT", None, None, default_hosts, False),
        (None, None, "https://studio.supremeai.lat/chat", None, default_hosts, False),
        (None, "https://evil.example", "https://other.example", None, default_hosts, False),
        (None, None, None, "guest", default_hosts, False),
        (None, None, None, "demo", default_hosts, False),
        (None, None, None, "public-guest", default_hosts, False),
        (None, None, None, "GUEST", default_hosts, False),
        (None, None, None, "sk-real-key", default_hosts, False),
        (None, None, None, None, [], True),
        (None, "https://preview.example", None, None, ["https://preview.example"], False),
        ("1", None, None, None, default_hosts, False),
    ]:
        add({
            "op": "is_guest_cost_guard_signal",
            "x_guest_mode": gm,
            "origin": org,
            "referer": rf,
            "token": tok,
            "studio_hosts": hosts,
            "verified_guest": vg,
        })

    # ------------------------------------------------------------------
    # 25. verify_client_auth_static (22 ops)
    # ------------------------------------------------------------------
    for tok, vg, ak, pool, sa, env_name in [
        (None, True, "master", "", "sa", "production"),
        ("", True, "master", "", "sa", "production"),
        (None, False, "", "", "", "production"),
        (None, False, "", "", "", ""),
        (None, False, "", "", "", "staging"),
        (None, False, "", "", "", "development"),
        (None, False, "   ", "", "", "development"),
        (None, False, "master", "", "", "development"),
        (None, False, "", "", "super", "development"),
        (None, False, "", "pool1,pool2", "", "development"),
        ("", False, "", "", "", "development"),
        ("any-tok", False, "", "", "", "development"),
        ("any-tok", False, "", "", "", "production"),
        ("master", False, "master", "", "", "production"),
        ("master", False, "  master  ", "", "", "production"),
        ("wrong", False, "master", "", "", "production"),
        ("k2", False, "master", "k1, k2 , k3", "", "production"),
        ("k3", False, "", "k1, , k3", "", "production"),
        ("super-1", False, "", "", "  super-1  ", "production"),
        ("super-1", False, "master", "k1", "super-1", "production"),
        ("k1", False, "", "k1", "", "development"),
        ("nope", False, "", "k1", "", "development"),
    ]:
        add({
            "op": "verify_client_auth_static",
            "token": tok,
            "verified_guest": vg,
            "api_key_env": ak,
            "api_keys_csv_env": pool,
            "superadmin_key_env": sa,
            "environment_env": env_name,
        })

    # ------------------------------------------------------------------
    # 26. require_operator_key (12 ops — includes UB-069 exact-match set)
    # ------------------------------------------------------------------
    for tok, op_keys in [
        (None, []),
        ("", []),
        ("op-1", []),
        (None, ["op-1"]),
        ("", ["op-1"]),
        ("op-1", ["op-1"]),
        ("op-2", ["op-1", "op-2"]),
        ("op-3", ["op-1", "op-2"]),
        (" op-1 ", ["op-1"]),
        ("OP-1", ["op-1"]),
        ("op-1", ["op-1", "op-1"]),
        ("guest", ["op-secret"]),
    ]:
        add({"op": "require_operator_key", "token": tok, "operator_keys": op_keys})

    return ops


def main() -> None:
    ops = build_ops()
    CORPUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(op, separators=(",", ":"), ensure_ascii=False) for op in ops]
    CORPUS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(lines)} ops to {CORPUS_PATH}")


if __name__ == "__main__":
    main()

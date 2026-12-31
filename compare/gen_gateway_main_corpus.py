#!/usr/bin/env python3
"""Generate deterministic differential-parity corpus for gateway_main."""
from __future__ import annotations

import json
import os
import random

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus", "gateway_main.txt")

BASE_POLICY = {
    "schema_version": "gateway-routing/1",
    "default_chain": "auto",
    "chains": {
        "auto": [
            {"provider": "groq", "model": "llama-3.1-8b-instant"},
            {"provider": "openai", "model": "gpt-4o-mini"},
            {"provider": "gemini", "model": "gemini-2.0-flash"},
        ],
        "fast": [
            {"provider": "groq", "model": "llama-3.1-8b-instant"},
        ],
        "smart": [
            {"provider": "anthropic", "model": "claude-sonnet-4-5"},
            {"provider": "openai", "model": "gpt-4o"},
        ],
    },
    "rate_limit": {"window_seconds": 60, "max_requests": 10},
    "api_keys": {
        "supremeai-key-alice-chat-0001": {
            "owner": "alice",
            "scopes": ["chat"],
            "env": "SUPREMEAI_API_KEY_ALICE",
        },
        "supremeai-key-bob-all-0000002": {
            "owner": "bob",
            "scopes": ["chat", "models"],
            "env": "SUPREMEAI_API_KEY_BOB",
            "rate_limit": {"window_seconds": 120, "max_requests": 50},
        },
        "supremeai-key-guest-ovrd-0003": {
            "owner": "guest",
            "scopes": ["chat", "models"],
            "env": "SUPREMEAI_API_KEY_GUEST",
            "rate_limit": {"window_seconds": 60, "max_requests": 2},
        },
        "supremeai-key-readonly-000004": {
            "owner": "ro",
            "scopes": ["models"],
            "env": "SUPREMEAI_API_KEY_RO",
        },
    },
}

BASE_ENV = {
    "SUPREMEAI_API_KEY_ALICE": "supremeai-live-alice-secret-11111",
    "SUPREMEAI_API_KEY_BOB": "supremeai-live-bob-secret-2222222",
    "SUPREMEAI_API_KEY_GUEST": "supremeai-live-guest-secret-33333",
    "SUPREMEAI_API_KEY_RO": "supremeai-live-ro-secret-44444444",
}


def build_ops() -> list[dict]:
    ops: list[dict] = []
    rng = random.Random(20261230)

    # 1. parse_limit (16 ops)
    for raw, default in [
        (None, 200),
        ("", 200),
        ("0", 200),
        ("-1", 200),
        ("-999999", 50),
        ("1", 200),
        ("42", 200),
        ("+77", 200),
        (" 128 ", 200),
        ("1048576", 100),
        ("abc", 200),
        ("12.5", 200),
        ("   ", 200),
        ("9999999999", 10),
        ("007", 200),
        ("nan", 5),
    ]:
        ops.append({"op": "parse_limit", "raw": raw, "default": default})

    # 2. check_body_size (22 ops)
    for cl, chunks, limit in [
        (None, [], 100),
        (None, [10, 20, 30], 100),
        (None, [50, 50], 100),
        (None, [50, 51], 100),
        (None, [101], 100),
        ("0", [], 100),
        ("100", [100], 100),
        ("101", [], 100),
        ("101", [5], 100),
        ("50", [60, 50], 100),  # dishonest small Content-Length caught by stream
        ("-5", [10], 100),
        ("", [10], 100),
        ("not-int", [10], 100),
        ("12.3", [10], 100),
        (" 99 ", [99], 100),
        ("+100", [100], 100),
        ("+101", [], 100),
        ("999999999", [], 1048576),
        (None, [0, 0, 1], 1),
        (None, [1, 1], 1),
        (None, [32, 32, 32, 32], 128),
        (None, [32, 32, 32, 33], 128),
    ]:
        ops.append({"op": "check_body_size", "content_length": cl, "chunks": chunks, "limit": limit})

    # 3. make_error with sanitization (14 ops)
    for status, et, code, msg, param in [
        (400, "invalid_request_error", "bad_req", "Plain error", None),
        (401, "authentication_error", "invalid_api_key", "Bad key sk-1234567890abcdefghijklmnop", "api_key"),
        (502, "api_error", "chain_exhausted", "Bearer eyJhbGciOiJIUzI1NiJ9.abcdef0123456789.sig failed", None),
        (500, "api_error", "internal", "Groq token gsk_abcdefghijklmnopqrstuvwxyz123456 leaked", None),
        (403, "permission_error", "insufficient_scope", "Key lacks required scope 'models'.", "scope"),
        (429, "rate_limit_error", "rate_limit_exceeded", "Slow down", None),
        (400, "invalid_request_error", "unicode_msg", "ত্রুটি হয়েছে sk-proj-abcdefghijklmnopqrstuvwxyz1234567890", "text"),
        (503, "api_error", "degraded", "memory degraded", None),
        (413, "invalid_request_error", "request_too_large", "Request body exceeds the 1024-byte limit.", None),
        (400, "invalid_request_error", "empty_msg", "", None),
        (400, "invalid_request_error", "param_only", "Invalid value", "temperature"),
        (502, "api_error", "multi_secret", "keys sk-aaaaaaaaaaaaaaaaaaaaaaaaaaaa and gsk_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", None),
        (404, "invalid_request_error", "not_found", "No model found", "model"),
        (400, "invalid_request_error", "gh_token", "Failed with ghp_1234567890abcdefghijklmnopqrstuvwxyz", None),
    ]:
        ops.append({"op": "make_error", "status": status, "err_type": et, "code": code, "message": msg, "param": param})

    # 4. redact_ledger (10 ops)
    ledger_cases = [
        [],
        [{"index": 0, "provider": "groq", "model": "llama", "outcome": "error", "status": 503, "latency_ms": 12, "detail": "upstream 503"}],
        [{"index": 0, "provider": "openai", "model": "gpt-4o", "outcome": "error", "status": 401, "detail": "bad key sk-1234567890abcdefghijklmnop", "headers": {"Authorization": "Bearer secret"}, "raw_body": "secret"}],
        [{"index": 1, "provider": "gemini", "detail": None, "status": 500, "extra_secret": "drop_me"}],
        [{"index": 0, "provider": "a", "detail": "gsk_abcdefghijklmnopqrstuvwxyz123456"}, {"index": 1, "provider": "b", "detail": "clean", "api_key": "nope"}],
        [{"provider": "x", "latency_ms": 45.5, "detail": 123}],
        [{"unknown_only": "gone"}],
        [{"index": 0, "outcome": "timeout", "detail": "Authorization: Bearer supersecrettokenvalue12345"}],
        [{"index": 0, "provider": "anthropic", "model": "claude", "outcome": "ok", "status": 200, "latency_ms": 99, "detail": "ok"}],
        [{"index": i, "provider": f"p{i}", "status": 502, "detail": f"fail {i}", "secret": "x"} for i in range(4)],
    ]
    for entries in ledger_cases:
        ops.append({"op": "redact_ledger", "entries": entries})

    # 5. authenticate (12 ops)
    for kh in [
        None,
        "",
        "supremeai-key-alice-chat-0001",
        "supremeai-key-bob-all-0000002",
        "supremeai-key-guest-ovrd-0003",
        "supremeai-key-readonly-000004",
        "supremeai-key-wrong-000000000",
        " ",
        "SUPREMEAI-KEY-ALICE-CHAT-0001",
        "supremeai-key-alice-chat-0001 ",
        "Bearer supremeai-key-alice-chat-0001",
        "sk-not-a-gateway-key",
    ]:
        ops.append({"op": "authenticate", "policy": BASE_POLICY, "env": BASE_ENV, "key_header": kh})

    # 6. require_scope (12 ops)
    for has_id, scopes, scope in [
        (True, ["chat"], "chat"),
        (True, ["chat"], "models"),
        (True, ["chat", "models"], "models"),
        (True, ["chat", "models"], "admin"),
        (True, [], "chat"),
        (False, [], "chat"),
        (False, ["chat"], "chat"),
        (True, ["models"], "chat"),
        (True, ["models"], "models"),
        (True, ["embeddings", "chat"], "embeddings"),
        (True, ["CHAT"], "chat"),
        (True, ["chat", "models", "memory"], "memory"),
    ]:
        ops.append({"op": "require_scope", "has_identity": has_id, "scopes": scopes, "scope": scope})

    # 7. client_ip (16 ops — includes UB-065 trailing comma fallback)
    for xff, peer in [
        (None, None),
        (None, ""),
        (None, "10.0.0.1"),
        ("", "10.0.0.2"),
        ("1.2.3.4", "10.0.0.3"),
        ("1.2.3.4, 5.6.7.8", "10.0.0.4"),
        ("1.2.3.4, 5.6.7.8, 9.9.9.9", "10.0.0.5"),
        (" 203.0.113.9 ", "10.0.0.6"),
        ("1.2.3.4, ", "10.0.0.7"),          # UB-065 trailing comma -> peer
        ("1.2.3.4, ", None),                # UB-065 trailing comma + no peer -> anonymous
        (",", "10.0.0.8"),
        ("   ", "10.0.0.9"),
        ("::1", "127.0.0.1"),
        ("2001:db8::1, 2001:db8::2", "127.0.0.1"),
        ("a,b,c", None),
        (" , , 8.8.4.4 ", None),
    ]:
        ops.append({"op": "client_ip", "xff": xff, "peer_host": peer})

    # 8. rate_limit_bucket (16 ops — pins UB-064 owner=="guest" override asymmetry)
    for owner, xff, peer, ov in [
        (None, None, "1.1.1.1", []),
        (None, "2.2.2.2", "1.1.1.1", ["alice"]),
        ("guest", None, "9.9.9.9", []),
        ("guest", None, "9.9.9.9", ["guest"]),             # UB-064!
        ("guest", "4.4.4.4, 5.5.5.5", "9.9.9.9", ["guest", "alice"]),  # UB-064!
        ("alice", None, "9.9.9.9", []),
        ("alice", None, "9.9.9.9", ["alice"]),
        ("alice", "7.7.7.7", "9.9.9.9", ["bob"]),
        ("bob", None, None, ["bob", "guest"]),
        ("", None, "3.3.3.3", [""]),
        ("guest", "1.1.1.1, ", "8.8.8.8", ["guest"]),
        ("enterprise", None, "10.0.0.1", ["enterprise"]),
        ("GUEST", None, "10.0.0.2", ["GUEST"]),
        ("guest", None, None, ["guest"]),
        ("ro", None, "10.0.0.3", ["ro"]),
        (None, None, None, ["guest"]),
    ]:
        ops.append({"op": "rate_limit_bucket", "owner": owner, "xff": xff, "peer_host": peer, "override_owners": ov})

    # 9. rate_limit_headers (8 ops)
    for mr, rem, rst in [
        (10, 9, 1700000060),
        (2, 9, 1700000060),
        (100, 0, 1700000100),
        (1, 0, 0),
        (50, 49, 1798677894),
        (5, 5, 1234567890),
        (1000, 999, 1700003600),
        (60, 1, 1700000001),
    ]:
        ops.append({"op": "rate_limit_headers", "max_requests": mr, "remaining": rem, "reset_epoch": rst})

    # 10. build_429 & build_guest_daily_429 (12 ops)
    for mr, ws, ra, rst in [
        (10, 60, 15, 1700000060),
        (10, 60, None, 1700000060),
        (10, 60, 0, 1700000060),
        (2, 120, 45, 1700000120),
        (100, 3600, 1, 1700003600),
        (5, 10, 9, 1700000010),
    ]:
        ops.append({"op": "build_429", "max_requests": mr, "window_s": ws, "retry_after_s": ra, "reset_epoch": rst})
    for mr, ra, rst in [
        (10, 3600, 1700086400),
        (10, None, 1700086400),
        (10, 0, 1700086400),
        (25, 120, 1700000120),
        (1, 86400, 1700086400),
        (50, 1800, 1700001800),
    ]:
        ops.append({"op": "build_guest_daily_429", "max_requests": mr, "retry_after_s": ra, "reset_epoch": rst})

    # 11. build_cors_origins (12 ops — pins UB-065 dedup asymmetry)
    for studio, extra in [
        ("", ""),
        ("   ", ""),
        ("http://localhost:3000", ""),
        ("https://studio.example.com", ""),
        (" https://studio.example.com ", ""),
        ("", "https://a.test, https://b.test"),
        ("http://localhost:3000", "http://localhost:3000, https://a.test"),  # UB-065!
        ("https://s.test", "https://s.test, https://s.test"),                # UB-065!
        ("", " , , https://only.test , "),
        ("https://supremeai-studio.pages.dev", "https://supremeai-studio.pages.dev"),
        ("http://127.0.0.1:5173", "http://127.0.0.1:8080"),
        ("https://a.bd", "https://b.bd,https://c.bd"),
    ]:
        ops.append({"op": "build_cors_origins", "studio_url": studio, "extra_csv": extra})

    # 12. check_metrics_access (10 ops)
    for exp, sup in [
        ("", None),
        ("", ""),
        ("", "anything"),
        ("   ", None),
        ("secret-tok", None),
        ("secret-tok", ""),
        ("secret-tok", "wrong"),
        ("secret-tok", "secret-tok"),
        (" secret-tok ", "secret-tok"),
        ("secret-tok", " secret-tok "),
    ]:
        ops.append({"op": "check_metrics_access", "expected": exp, "supplied": sup})

    # 13. health_and_models (8 ops)
    for deg in (False, True):
        ops.append({"op": "health_and_models", "policy": BASE_POLICY, "env": BASE_ENV, "memory_degraded": deg})
    single_pol = {
        "schema_version": "gateway-routing/1",
        "default_chain": "zeta",
        "chains": {
            "zeta": [{"provider": "openai", "model": "gpt-4o"}],
            "alpha": [{"provider": "groq", "model": "mixtral-8x7b"}, {"provider": "openai", "model": "gpt-4o"}],
        },
        "rate_limit": {"window_seconds": 60, "max_requests": 10},
    }
    for deg in (False, True):
        ops.append({"op": "health_and_models", "policy": single_pol, "env": {}, "memory_degraded": deg})
    dup_pol = {
        "schema_version": "gateway-routing/1",
        "default_chain": "c1",
        "chains": {
            "c2": [{"provider": "openai", "model": "m2"}, {"provider": "groq", "model": "m1"}],
            "c1": [{"provider": "gemini", "model": "m1"}, {"provider": "mistral", "model": "m3"}],
        },
        "rate_limit": {"window_seconds": 60, "max_requests": 5},
    }
    for deg in (False, True):
        ops.append({"op": "health_and_models", "policy": dup_pol, "env": {}, "memory_degraded": deg})
    ops.append({"op": "health_and_models", "policy": {**single_pol, "default_chain": "only", "chains": {"only": [{"provider": "anthropic", "model": "z-model"}]}}, "env": {}, "memory_degraded": False})
    ops.append({"op": "health_and_models", "policy": {**single_pol, "default_chain": "only", "chains": {"only": [{"provider": "anthropic", "model": "z-model"}]}}, "env": {}, "memory_degraded": True})

    # 14. sse_frame & openai_chunk (16 ops)
    for ev, data in [
        ("chat.completion.chunk", "{\"a\":1}"),
        ("done", "[DONE]"),
        ("error", "{\"error\":{\"code\":\"x\"}}"),
        ("ping", ""),
        ("chunk", "বাংলা টেক্সট"),
        ("custom", "line"),
    ]:
        ops.append({"op": "sse_frame", "event": ev, "data": data})
    for cid, cr, mod, delta, fr in [
        ("chatcmpl-1", 1700000000, "openai/gpt-4o", {"role": "assistant", "content": "hi"}, None),
        ("chatcmpl-2", 1700000001, "groq/llama", {}, "stop"),
        ("chatcmpl-3", 1700000002, "groq/llama", None, "length"),
        ("chatcmpl-4", 1700000003, "anthropic/claude", {"content": "হ্যালো বিশ্ব"}, None),
        ("chatcmpl-5", 0, "m", {"content": ""}, None),
        ("chatcmpl-6", 1700000005, "p/m", {"content": "a\"b\\c"}, "tool_calls"),
        ("chatcmpl-7", 1700000006, "p/m", [], None),
        ("chatcmpl-8", 1700000007, "p/m", {"content": "ok"}, "stop"),
        ("chatcmpl-9", 1700000008, "p/m", {"role": "assistant"}, None),
        ("chatcmpl-10", 1700000009, "p/m", False, "stop"),
    ]:
        ops.append({"op": "openai_chunk", "completion_id": cid, "created": cr, "model": mod, "delta": delta, "finish_reason": fr})

    # 15. relay_stream (18 ops — happy path, failover before chunk, mid-stream error/exc, secret redaction, exhaustion)
    c2 = [{"provider": "groq", "model": "llama"}, {"provider": "openai", "model": "gpt-4o"}]
    c3 = c2 + [{"provider": "gemini", "model": "flash"}]
    relay_cases = [
        # Single endpoint success
        ([c2[0]], [[{"kind": "chunk", "delta": {"content": "hi"}, "finish_reason": None}, {"kind": "chunk", "delta": {}, "finish_reason": "stop"}]]),
        # Failover on pre-chunk ProviderError
        (c2, [[{"kind": "error", "message": "503 busy"}], [{"kind": "chunk", "delta": {"content": "from-openai"}, "finish_reason": "stop"}]]),
        # Failover on pre-chunk TransportException
        (c2, [[{"kind": "exc", "message": "connection reset"}], [{"kind": "chunk", "delta": {"content": "recovered"}, "finish_reason": "stop"}]]),
        # Failover on empty stream (0 events)
        (c2, [[], [{"kind": "chunk", "delta": {"content": "second"}, "finish_reason": "stop"}]]),
        # 3-endpoint chain: ep0 error, ep1 exc, ep2 chunk
        (c3, [[{"kind": "error", "message": "429"}], [{"kind": "exc", "message": "timeout"}], [{"kind": "chunk", "delta": {"content": "third"}, "finish_reason": "stop"}]]),
        # Mid-stream ProviderError -> NO failover, emits error without [DONE]
        (c2, [[{"kind": "chunk", "delta": {"content": "part1"}, "finish_reason": None}, {"kind": "error", "message": "boom sk-1234567890abcdefghijklmnop"}], [{"kind": "chunk", "delta": {"content": "never"}, "finish_reason": "stop"}]]),
        # Mid-stream ProviderError with empty message -> default message
        (c2, [[{"kind": "chunk", "delta": {"content": "p"}, "finish_reason": None}, {"kind": "error", "message": ""}], []]),
        # Mid-stream TransportException -> NO failover, sanitized + 300-char truncated
        (c2, [[{"kind": "chunk", "delta": {"content": "p"}, "finish_reason": None}, {"kind": "exc", "message": "broken pipe " + "x" * 350}], []]),
        # Mid-stream TransportException with secret
        (c2, [[{"kind": "chunk", "delta": {"content": "p"}, "finish_reason": None}, {"kind": "exc", "message": "fail gsk_abcdefghijklmnopqrstuvwxyz123456"}], []]),
        # All endpoints fail pre-chunk -> chain_exhausted + [DONE]
        (c2, [[{"kind": "error", "message": "e1"}], [{"kind": "exc", "message": "e2"}]]),
        # Empty chain -> chain_exhausted + [DONE]
        ([], []),
        # All endpoints yield 0 events -> chain_exhausted + [DONE]
        (c2, [[], []]),
        # Multiple chunks + Unicode
        ([c2[0]], [[{"kind": "chunk", "delta": {"role": "assistant"}, "finish_reason": None}, {"kind": "chunk", "delta": {"content": "আসসালামু "}, "finish_reason": None}, {"kind": "chunk", "delta": {"content": "আলাইকুম"}, "finish_reason": None}, {"kind": "chunk", "delta": {}, "finish_reason": "stop"}]]),
        # Chunk with null delta -> {}
        ([c2[0]], [[{"kind": "chunk", "delta": None, "finish_reason": "stop"}]]),
        # Mid-stream exc with Bengali chars > 300
        ([c2[0]], [[{"kind": "chunk", "delta": {"content": "ক"}, "finish_reason": None}, {"kind": "exc", "message": "অ" * 310}]]),
        # Failover on ep0 empty, ep1 error, ep2 exc -> exhausted
        (c3, [[], [{"kind": "error", "message": "err"}], [{"kind": "exc", "message": "exc"}]]),
        # Failover ep0 error -> ep1 chunk -> ep1 mid-stream error
        (c2, [[{"kind": "error", "message": "pre"}], [{"kind": "chunk", "delta": {"content": "ok"}, "finish_reason": None}, {"kind": "error", "message": "mid"}]]),
        # Ep0 chunk with stop -> completes cleanly without touching ep1
        (c2, [[{"kind": "chunk", "delta": {"content": "done"}, "finish_reason": "stop"}], [{"kind": "chunk", "delta": {"content": "unused"}, "finish_reason": "stop"}]]),
    ]
    for idx, (ch, st) in enumerate(relay_cases):
        ops.append({"op": "relay_stream", "chain": ch, "streams": st, "completion_id": f"chatcmpl-r{idx}", "created": 1700000000 + idx})

    # 16. parse_completion (20 ops — pins UB-062 TypeError on non-dict JSON!)
    for body in [
        "not json at all",
        "",
        "{broken",
        "[1,2,3]",                          # UB-062 TypeError!
        "\"just a string\"",               # UB-062 TypeError!
        "42",                              # UB-062 TypeError!
        "true",                            # UB-062 TypeError!
        "null",                            # UB-062 TypeError!
        "{}",
        "{\"choices\":[]}",
        "{\"choices\":null}",
        "{\"choices\":false}",
        "{\"choices\":0}",
        "{\"choices\":\"\"}",
        "{\"choices\":[{\"message\":{\"content\":\"hello\"}}]}",
        "{\"choices\":[{\"message\":{\"content\":\"বাংলা\"}}],\"usage\":{\"prompt_tokens\":3,\"completion_tokens\":2,\"total_tokens\":5}}",
        "{\"choices\":[{\"message\":{\"role\":\"assistant\"}}]}",
        "{\"choices\":[{\"message\":null}]}",
        "{\"choices\":[{\"text\":\"legacy\"}],\"usage\":null}",
        "{\"choices\":{\"nonlist\":1}}",
    ]:
        ops.append({"op": "parse_completion", "body": body})

    # 17. chat_route (36 ops — auth, scope, body size, JSON, messages, capability, chain, forwarded keys, stream)
    caps = [
        {"name": "coding", "provider": "anthropic", "model": "claude-sonnet-4-5", "alias": "cap-code"},
        {"name": "fast", "provider": "groq", "model": "llama-3.3-70b", "alias": "cap-fast"},
    ]
    msg1 = [{"role": "user", "content": "hi"}]
    chat_cases = [
        # Guest happy path (auto chain)
        (None, None, json.dumps({"messages": msg1}), 1048576, 200, []),
        # Authenticated alice happy path
        ("supremeai-key-alice-chat-0001", None, json.dumps({"messages": msg1, "model": "fast"}), 1048576, 200, []),
        # Invalid key -> 401
        ("bad-key", None, json.dumps({"messages": msg1}), 1048576, 200, []),
        # Readonly key lacks chat scope -> 403
        ("supremeai-key-readonly-000004", None, json.dumps({"messages": msg1}), 1048576, 200, []),
        # Content-Length bad -> 400
        (None, "xyz", json.dumps({"messages": msg1}), 1048576, 200, []),
        # Content-Length too large -> 413
        (None, "5000", json.dumps({"messages": msg1}), 100, 200, []),
        # Body exceeds max_request_bytes -> 413
        (None, None, json.dumps({"messages": [{"role": "user", "content": "x" * 200}]}), 100, 200, []),
        # Malformed JSON -> 400
        (None, None, "{bad json", 1048576, 200, []),
        # Non-object JSON -> missing_messages
        (None, None, "[1,2,3]", 1048576, 200, []),
        # Missing messages -> 400
        (None, None, "{}", 1048576, 200, []),
        # Empty messages -> 400
        (None, None, json.dumps({"messages": []}), 1048576, 200, []),
        # Messages not a list -> 400
        (None, None, json.dumps({"messages": "hi"}), 1048576, 200, []),
        # Too many messages -> 400
        (None, None, json.dumps({"messages": msg1 * 4}), 1048576, 3, []),
        # Exact max_messages -> ok
        (None, None, json.dumps({"messages": msg1 * 3}), 1048576, 3, []),
        # Unknown model -> 400
        (None, None, json.dumps({"messages": msg1, "model": "nonexistent-model"}), 1048576, 200, []),
        # Non-string model (int) falls back to "auto"
        (None, None, json.dumps({"messages": msg1, "model": 123}), 1048576, 200, []),
        # Null model falls back to "auto"
        (None, None, json.dumps({"messages": msg1, "model": None}), 1048576, 200, []),
        # Specific model inside chain reorders it first
        (None, None, json.dumps({"messages": msg1, "model": "gpt-4o-mini"}), 1048576, 200, []),
        # Named chain "smart"
        (None, None, json.dumps({"messages": msg1, "model": "smart"}), 1048576, 200, []),
        # Capability with prefix "capability:coding"
        (None, None, json.dumps({"messages": msg1, "model": "capability:coding"}), 1048576, 200, caps),
        # Capability without prefix matching cap name "fast"
        (None, None, json.dumps({"messages": msg1, "model": "fast"}), 1048576, 200, caps),
        # Capability prefix for unknown cap falls back to chain_for -> unknown_model
        (None, None, json.dumps({"messages": msg1, "model": "capability:unknown"}), 1048576, 200, caps),
        # Empty capability: prefix -> falls back to chain_for -> unknown_model
        (None, None, json.dumps({"messages": msg1, "model": "capability:"}), 1048576, 200, caps),
        # Stream=true + forwarded keys (all non-null)
        (None, None, json.dumps({"messages": msg1, "stream": True, "temperature": 0.5, "top_p": 0.9, "max_tokens": 100, "seed": 42, "stop": ["END"]}), 1048576, 200, []),
        # Stream truthy (1) & null forwarded keys dropped
        (None, None, json.dumps({"messages": msg1, "stream": 1, "temperature": None, "max_tokens": 0, "user": "u1", "unknown_knob": 99}), 1048576, 200, []),
        # All 13 FORWARDED_KEYS
        (None, None, json.dumps({
            "messages": msg1,
            "temperature": 0.7, "top_p": 1.0, "max_tokens": 50, "max_completion_tokens": 60,
            "stop": "\n", "presence_penalty": 0.1, "frequency_penalty": 0.2, "seed": 7,
            "user": "alice", "n": 1, "tools": [], "tool_choice": "auto", "response_format": {"type": "json_object"},
        }), 1048576, 200, []),
        # Stream=false explicitly
        (None, None, json.dumps({"messages": msg1, "stream": False}), 1048576, 200, []),
        # Stream="" (falsy)
        (None, None, json.dumps({"messages": msg1, "stream": ""}), 1048576, 200, []),
        # Bob key with chat+models scope
        ("supremeai-key-bob-all-0000002", None, json.dumps({"messages": msg1, "model": "auto"}), 1048576, 200, []),
        # Guest override key
        ("supremeai-key-guest-ovrd-0003", None, json.dumps({"messages": msg1, "model": "claude-sonnet-4-5"}), 1048576, 200, []),
        # Unicode messages under byte limit
        (None, None, json.dumps({"messages": [{"role": "user", "content": "হ্যালো সুপ্রিম এআই"}]}, ensure_ascii=False), 1048576, 200, []),
        # Multi-byte UTF-8 body exceeding byte limit
        (None, None, json.dumps({"messages": [{"role": "user", "content": "আ" * 50}]}, ensure_ascii=False), 100, 200, []),
        # Empty string model -> unknown_model
        (None, None, json.dumps({"messages": msg1, "model": ""}), 1048576, 200, []),
        # Capability router present, model is non-str -> falls back to auto
        (None, None, json.dumps({"messages": msg1, "model": False}), 1048576, 200, caps),
        # Capability router present, model not in caps -> static chain
        (None, None, json.dumps({"messages": msg1, "model": "smart"}), 1048576, 200, caps),
        # Exact Content-Length == limit
        (None, "44", json.dumps({"messages": [{"role": "user", "content": "ok"}]}), 44, 200, []),
    ]
    for kh, cl, body, mrb, mm, cp in chat_cases:
        ops.append({
            "op": "chat_route",
            "policy": BASE_POLICY,
            "env": BASE_ENV,
            "key_header": kh,
            "content_length": cl,
            "body": body,
            "max_request_bytes": mrb,
            "max_messages": mm,
            "capabilities": cp,
        })

    # 18. memory_store_req (24 ops — includes UB-063/UB-065 edge cases)
    for body in [
        "{bad",
        "[1,2]",
        "\"str\"",
        "{}",
        json.dumps({"text": ""}),
        json.dumps({"text": "   \t\n  "}),
        json.dumps({"text": 123}),
        json.dumps({"text": None}),
        json.dumps({"text": "a" * 10000}),
        json.dumps({"text": "a" * 10001}),
        json.dumps({"text": "অ" * 10000}, ensure_ascii=False),  # 10000 Unicode chars ok!
        json.dumps({"text": "অ" * 10001}, ensure_ascii=False),  # 10001 Unicode chars rejected!
        json.dumps({"text": "hello"}),
        json.dumps({"text": "hello", "namespace": "notes"}),
        json.dumps({"text": "hello", "namespace": "   "}),      # UB-065 whitespace-only namespace allowed!
        json.dumps({"text": "hello", "namespace": ""}),
        json.dumps({"text": "hello", "namespace": "n" * 64}),
        json.dumps({"text": "hello", "namespace": "n" * 65}),
        json.dumps({"text": "hello", "namespace": None}),
        json.dumps({"text": "hello", "namespace": 123}),
        json.dumps({"text": "hello", "id": "item-1", "metadata": {"k": "v"}}),
        json.dumps({"text": "hello", "id": None}),
        json.dumps({"text": "hello", "id": 99}),
        json.dumps({"text": "hello", "metadata": [1, 2]}),
    ]:
        ops.append({"op": "memory_store_req", "body": body})

    # 19. memory_search_post (24 ops)
    for body in [
        "{bad",
        "[]",
        "{}",
        json.dumps({"query": ""}),
        json.dumps({"query": "   "}),
        json.dumps({"query": 123}),
        json.dumps({"query": "hello"}),
        json.dumps({"query": "hello", "top_k": 1}),
        json.dumps({"query": "hello", "top_k": 256}),
        json.dumps({"query": "hello", "top_k": 0}),
        json.dumps({"query": "hello", "top_k": -1}),
        json.dumps({"query": "hello", "top_k": 257}),
        json.dumps({"query": "hello", "top_k": True}),
        json.dumps({"query": "hello", "top_k": False}),
        json.dumps({"query": "hello", "top_k": 5.0}),
        json.dumps({"query": "hello", "top_k": "5"}),
        json.dumps({"query": "hello", "top_k": None}),
        json.dumps({"query": "hello", "namespace": "ns1"}),
        json.dumps({"query": "hello", "namespace": None}),
        json.dumps({"query": "hello", "namespace": 123}),
        json.dumps({"query": "hello", "score_threshold": 0.5}),
        json.dumps({"query": "hello", "score_threshold": 1}),
        json.dumps({"query": "hello", "score_threshold": True}),
        json.dumps({"query": "hello", "score_threshold": "0.5"}),
    ]:
        ops.append({"op": "memory_search_post", "body": body})

    # 20. memory_search_get (18 ops — pins UB-063 top_k=-1 / 0 / 99999 accepted!)
    for q, query, tk, ns in [
        (None, None, None, None),
        ("", "", None, None),
        ("hello", None, None, None),
        (None, "world", None, None),
        ("first", "second", None, None),
        ("", "fallback", None, None),
        ("hello", None, "10", "notes"),
        ("hello", None, "0", None),       # UB-063!
        ("hello", None, "-1", None),      # UB-063!
        ("hello", None, "-999", None),    # UB-063!
        ("hello", None, "10000", None),   # UB-063!
        ("hello", None, "abc", None),
        ("hello", None, "", None),
        ("hello", None, "5.5", None),
        ("hello", None, "+7", "ns"),
        ("hello", None, " 12 ", ""),
        ("বাংলা", None, "3", "bn"),
        ("   ", None, "5", None),         # non-empty whitespace q is accepted in GET!
    ]:
        ops.append({"op": "memory_search_get", "q": q, "query": query, "top_k": tk, "namespace": ns})

    # 21. consensus_plan & consensus_summary (14 ops)
    for provs in [
        ["groq", "gemini"],
        ["groq", "openai", "anthropic", "missing"],
        ["gemini", "groq"],
        [],
        ["unknown"],
    ]:
        ops.append({"op": "consensus_plan", "policy": BASE_POLICY, "env": BASE_ENV, "providers": provs})
    no_auto_pol = {
        "schema_version": "gateway-routing/1",
        "default_chain": "only",
        "chains": {"only": [{"provider": "groq", "model": "llama"}]},
        "rate_limit": {"window_seconds": 60, "max_requests": 5},
    }
    ops.append({"op": "consensus_plan", "policy": no_auto_pol, "env": {}, "providers": ["groq", "gemini"]})

    for slots in [
        [],
        [{"provider": "groq", "status": 200, "slot": "groq/llama", "error": None}, {"provider": "gemini", "status": 200, "slot": "gemini/flash", "error": None}],
        [{"provider": "groq", "status": 200, "slot": "groq/llama", "error": None}, {"provider": "gemini", "status": 503, "slot": None, "error": "no endpoint configured for provider"}],
        [{"provider": "groq", "status": 299, "slot": "groq/llama", "error": None}, {"provider": "gemini", "status": 300, "slot": "gemini/flash", "error": None}],
        [{"provider": "groq", "status": 199, "slot": "groq/llama", "error": None}, {"provider": "gemini", "status": None, "slot": None, "error": "err sk-1234567890abcdefghijklmnop"}],
        [{"provider": "unknown", "status": 0, "slot": None, "error": "boom " + "z" * 250}],
        [{"provider": "stealth-web", "status": 201, "slot": None, "error": None}, {"provider": "groq", "status": 204, "slot": "groq/llama", "error": None}, {"provider": "gemini", "status": 500, "slot": "gemini/flash", "error": "gsk_abcdefghijklmnopqrstuvwxyz123456"}],
        [{"provider": "unknown", "status": 0, "slot": None, "error": "আ" * 220}],
    ]:
        ops.append({"op": "consensus_summary", "slots": slots})

    # 22. Fuzz burst (50 randomized valid & edge ops across families)
    for i in range(50):
        choice = i % 5
        if choice == 0:
            chunks = [rng.randint(0, 60) for _ in range(rng.randint(0, 5))]
            lim = rng.randint(10, 150)
            cl = None if rng.random() < 0.5 else str(rng.randint(-5, 200))
            ops.append({"op": "check_body_size", "content_length": cl, "chunks": chunks, "limit": lim})
        elif choice == 1:
            hops = [f"10.0.{rng.randint(0,9)}.{rng.randint(1,254)}" for _ in range(rng.randint(1, 3))]
            xff = ", ".join(hops) + (", " if rng.random() < 0.25 else "")
            peer = None if rng.random() < 0.3 else f"192.168.1.{rng.randint(1,99)}"
            ops.append({"op": "client_ip", "xff": xff, "peer_host": peer})
        elif choice == 2:
            owner = rng.choice([None, "guest", "alice", "bob", "charlie"])
            ovs = rng.sample(["guest", "alice", "bob"], rng.randint(0, 3))
            ops.append({"op": "rate_limit_bucket", "owner": owner, "xff": None, "peer_host": f"10.1.0.{i}", "override_owners": ovs})
        elif choice == 3:
            tk = rng.choice(["-5", "0", "1", "5", "256", "999", "bad", None])
            ops.append({"op": "memory_search_get", "q": f"q{i}" if i % 2 == 0 else None, "query": f"alt{i}", "top_k": tk, "namespace": None if i % 3 == 0 else f"ns{i}"})
        else:
            raw = rng.choice([None, "", "0", "-3", str(rng.randint(1, 5000)), f" {rng.randint(1,99)} ", "bad"])
            ops.append({"op": "parse_limit", "raw": raw, "default": rng.randint(1, 500)})

    return ops


def main() -> None:
    ops = build_ops()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for op in ops:
            f.write(json.dumps(op, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

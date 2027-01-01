#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M41 chat_streaming_and_discovery parity suite."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "chat_streaming_and_discovery.txt"


def main() -> None:
    long_valid_err = "Vision model unavailable: " + ("a" * 150) + " (tried: gemini, groq, openrouter)"
    cases: list[dict] = [
        # source_discovery_chat._safe_title
        {"op": "safe_title", "value": None},
        {"op": "safe_title", "value": 42},
        {"op": "safe_title", "value": "  Hello   <world> & \"friends\" 'ok'  "},
        {"op": "safe_title", "value": "MD [link](x) *b* _i_ `code` {a} #h !img |pipe| \\esc"},
        {"op": "safe_title", "value": "x" * 350},
        # source_discovery_chat._safe_link
        {"op": "safe_link", "value": "https://example.com/news?a=1&b=2#top"},
        {"op": "safe_link", "value": "https://example.com:443/ok"},
        {"op": "safe_link", "value": "https://example.com:8443/nope"},
        {"op": "safe_link", "value": "http://example.com/insecure"},
        {"op": "safe_link", "value": "https://user:pass@example.com/"},
        {"op": "safe_link", "value": "https://localhost/admin"},
        {"op": "safe_link", "value": "https://foo.local/bar"},
        {"op": "safe_link", "value": "https://svc.internal/v1"},
        {"op": "safe_link", "value": "https://8.8.8.8/dns"},
        {"op": "safe_link", "value": "https://[2001:db8::1]/v6"},
        {"op": "safe_link", "value": "https://example.com/has space"},
        {"op": "safe_link", "value": "https://example.com/বাংলা"},
        {"op": "safe_link", "value": "https://example.com/" + ("a" * 2040)},
        # source_discovery_chat.is_bengali_request
        {"op": "is_bengali_request", "text": "hello", "pref": "bn-BD"},
        {"op": "is_bengali_request", "text": "বাংলা খবর", "pref": "en-US"},
        {"op": "is_bengali_request", "text": "বাংলা খবর দাও", "pref": None},
        {"op": "is_bengali_request", "text": "ajker khobor ki?", "pref": ""},
        {"op": "is_bengali_request", "text": "latest tech news", "pref": None},
        {"op": "is_bengali_request", "text": 123, "pref": None},
        # source_discovery_chat.render_discovery
        {"op": "render_discovery", "payload": {"status": "needs_clarification"}, "bengali": False},
        {"op": "render_discovery", "payload": {"status": "needs_clarification"}, "bengali": True},
        {"op": "render_discovery", "payload": {"status": "consent_required", "source": "ArXiv *API*"}, "bengali": False},
        {"op": "render_discovery", "payload": {"status": "consent_required", "source": ""}, "bengali": True},
        {"op": "render_discovery", "payload": {"status": "no_results", "executed": True}, "bengali": False},
        {"op": "render_discovery", "payload": {"status": "no_results", "executed": False}, "bengali": False},
        {
            "op": "render_discovery",
            "bengali": False,
            "payload": {
                "status": "ok",
                "executed": True,
                "source": "Wikipedia",
                "results": [
                    {"title": "Quantum <Computing>", "url": "https://en.wikipedia.org/wiki/Quantum", "published": "2026-12-01", "snippet": "Overview [1]"},
                    {"title": "Bad IP", "url": "https://127.0.0.1/x", "snippet": "ignored"},
                    {"title": "Second Entry", "url": "https://example.org/p2"},
                ],
            },
        },
        {
            "op": "render_discovery",
            "bengali": True,
            "payload": {
                "status": "ok",
                "executed": True,
                "source": "বিজ্ঞান পোর্টাল",
                "results": [
                    {"title": "কৃত্রিম বুদ্ধিমত্তা", "url": "https://example.org/ai", "snippet": "সংক্ষিপ্তসার"},
                ],
            },
        },
        {"op": "render_discovery", "bengali": False, "payload": {"status": "ok", "executed": True, "results": [{"title": "Unsafe", "url": "http://example.com"}]}},
        # chat_completion/streaming._safe_stream_error
        {"op": "safe_stream_error", "raw": ""},
        {"op": "safe_stream_error", "raw": "No approved free model available"},
        {"op": "safe_stream_error", "raw": "Vision model unavailable: no vision key configured"},
        {"op": "safe_stream_error", "raw": "Gemini quota exhausted or rate-limited (tried: gemini, groq, openrouter)"},
        {"op": "safe_stream_error", "raw": long_valid_err},  # UB-167a
        {"op": "safe_stream_error", "raw": "Provider groq returned 200"},  # UB-167b
        {"op": "safe_stream_error", "raw": "Provider openrouter returned 502"},
        {"op": "safe_stream_error", "raw": "Provider groq model llama-3.3-70b-versatile timed out"},
        {"op": "safe_stream_error", "raw": "Degenerate repetition loop detected from model google/gemini:free"},
        {"op": "safe_stream_error", "raw": "Upstream returned empty body"},
        {"op": "safe_stream_error", "raw": "API route deadline exceeded"},
        {"op": "safe_stream_error", "raw": "ConnectionError: https://internal.host:8080 bearer=sk-secret"},
        # chat_completion/streaming._aiter_stream_first_token deterministic simulation
        {
            "op": "simulate_first_token",
            "entered": 100.0,
            "connect_timeout_s": 5.0,
            "first_token_timeout_s": 8.0,
            "heartbeat_ceiling_s": 30.0,
            "events": [
                {"t": 101.0, "kind": "status"},
                {"t": 106.0, "kind": "heartbeat"},
                {"t": 112.0, "kind": "event", "has_delta": True},
                {"t": 150.0, "kind": "event", "has_delta": True},
            ],
        },
        {
            "op": "simulate_first_token",
            "entered": 100.0,
            "connect_timeout_s": 5.0,
            "first_token_timeout_s": 8.0,
            "heartbeat_ceiling_s": 12.0,
            "events": [
                {"t": 101.0, "kind": "status"},
                {"t": 107.0, "kind": "heartbeat"},
                {"t": 113.0, "kind": "event", "has_delta": True},
            ],
        },
        {
            "op": "simulate_first_token",
            "entered": 100.0,
            "connect_timeout_s": 5.0,
            "first_token_timeout_s": 8.0,
            "route_deadline": 104.0,
            "events": [
                {"t": 104.5, "kind": "status"},
            ],
        },
        {
            "op": "simulate_first_token",
            "entered": 100.0,
            "connect_timeout_s": 5.0,
            "first_token_timeout_s": 8.0,
            "events": [
                {"t": 101.0, "kind": "status"},
                {"t": 102.0, "kind": "event", "has_delta": False, "has_tool_calls": True},
                {"t": 140.0, "kind": "event", "has_delta": False},
            ],
        },
        # free_model_discovery._extract_free_aggregator_model + filter_free_catalog
        {"op": "extract_free_model", "item": {"id": "google/gemma:free", "pricing": {"prompt": "0", "completion": "0.0"}}},
        {"op": "extract_free_model", "item": {"id": "google/gemma:free", "pricing": {"prompt": "-0.0", "completion": "+0.00", "request": "0e-6"}}},  # UB-167c
        {"op": "extract_free_model", "item": {"id": "google/gemma:free", "pricing": {"prompt": "0", "completion": "0", "image": "0.001"}}},
        {"op": "extract_free_model", "item": {"id": "google/gemma", "pricing": {"prompt": "0", "completion": "0"}}},
        {"op": "extract_free_model", "item": {"id": "google/gemma:free", "pricing": {"prompt": "0"}}},
        {"op": "extract_free_model", "item": {"id": "google/gemma:free", "pricing": {"prompt": False, "completion": 0}}},
        {"op": "extract_free_model", "item": {"id": "google/gemma:free", "pricing": {"prompt": "NaN", "completion": "0"}}},
        {
            "op": "filter_free_catalog",
            "route_models": ["a:free", "b:free", "c:free", "d:free"],
            "listings": [
                {"id": "a:free", "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "a:free", "pricing": {"prompt": "0.0001", "completion": "0"}},
                {"id": "b:free", "pricing": {"prompt": 0, "completion": "0.00"}},
                {"id": "c:free", "pricing": {"prompt": "0", "completion": "0", "web_search": "0.01"}},
                {"id": "extra:free", "pricing": {"prompt": "0", "completion": "0"}},
            ],
        },
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

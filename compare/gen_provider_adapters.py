#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M46 provider_adapters parity suite."""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "provider_adapters.txt"


def _fp(provider: str, base_url: str, api_key: str, key_hex: str) -> str:
    payload = json.dumps([provider, base_url.rstrip("/"), api_key], separators=(",", ":")).encode("utf-8")
    return hmac.digest(bytes.fromhex(key_hex), b"supremeai:free-route:v1\x00" + payload, "sha256").hex()


def main() -> None:
    salt = "0123456789abcdef" * 4
    groq_base = "https://api.groq.com/openai/v1"
    groq_key = "gsk_approved_key_0001"
    gem_base = "https://generativelanguage.googleapis.com/v1beta/openai"
    gem_key = "AIzaSy_approved_gem_001"
    or_base = "https://openrouter.ai/api/v1"
    or_key = "sk-or-v1-approved-001"

    policy_obj = [
        {
            "provider": "groq",
            "base_url": groq_base,
            "key_hmac_sha256": _fp("groq", groq_base, groq_key, salt),
            "models": ["llama-3.3-70b", "qwen-32b", "gemma-9b"],
            "vision_models": [],
            "expires_at": "2030-01-01T00:00:00Z",
        },
        {
            "provider": "gemini",
            "base_url": gem_base,
            "key_hmac_sha256": _fp("gemini", gem_base, gem_key, salt),
            "models": ["gemini-2.5-flash", "gemini-2.5-flash-lite"],
            "vision_models": ["gemini-2.5-flash"],
            "expires_at": "2030-01-01T00:00:00Z",
        },
        {
            "provider": "openrouter",
            "base_url": or_base,
            "key_hmac_sha256": _fp("openrouter", or_base, or_key, salt),
            "models": ["m1:free", "m2:free", "m3:free"],
            "vision_models": [],
            "expires_at": "2030-01-01T00:00:00Z",
        },
    ]
    policy_raw = json.dumps(policy_obj, separators=(",", ":"))

    cases: list[dict] = [
        # completion_text
        {"op": "completion_text", "data": {"choices": [{"message": {"content": "hello world"}}]}},
        {"op": "completion_text", "data": {"choices": [{"message": {"content": None}}]}},
        {"op": "completion_text", "data": {"choices": [{"text": "legacy text"}]}},
        {"op": "completion_text", "data": {"choices": [{"message": {"content": True}}]}},  # UB-173c
        {"op": "completion_text", "data": {"choices": []}},
        {"op": "completion_text", "data": "not-a-dict"},
        # openrouter_headers
        {"op": "openrouter_headers", "provider": "groq", "openrouter_referer": "https://a.test", "render_url": "", "default_referer": ""},
        {"op": "openrouter_headers", "provider": "openrouter", "openrouter_referer": "https://custom.test", "render_url": "https://r.test", "default_referer": ""},
        {"op": "openrouter_headers", "provider": "openrouter", "openrouter_referer": "", "render_url": "https://r.test", "default_referer": ""},
        {"op": "openrouter_headers", "provider": "openrouter", "openrouter_referer": "", "render_url": "", "default_referer": ""},
        # mask_host
        {"op": "mask_host", "url": "https://supremeai-worker.paykaribazaronline.workers.dev/v1/chat?secret=xyz"},
        {"op": "mask_host", "url": "https://short.io/api"},
        {"op": "mask_host", "url": "https://ab.abcdefghij/path"},  # UB-173d
        {"op": "mask_host", "url": "https://user:pass@relay.example.com:8443/v1"},
        {"op": "mask_host", "url": "https://[::1/bad"},
        {"op": "mask_host", "url": ""},
        # normalize_stealth_url
        {"op": "normalize_stealth_url", "url": ""},
        {"op": "normalize_stealth_url", "url": "  \"'https://relay.example.com'\"  "},
        {"op": "normalize_stealth_url", "url": "https://https://relay.example.com/dispatch"},
        {"op": "normalize_stealth_url", "url": "https://relay.example.com/api/chat?token=1"},  # UB-173a
        {"op": "normalize_stealth_url", "url": "https://relay.example.com/webhook/telegram"},  # UB-173a
        {"op": "normalize_stealth_url", "url": "https://relay.example.com/mcp"},
        {"op": "normalize_stealth_url", "url": "https://relay.example.com/v1"},
        {"op": "normalize_stealth_url", "url": "https://relay.example.com/v1/chat/completions"},
        {"op": "normalize_stealth_url", "url": "relay.example.com / chat"},
        # has_image_input
        {"op": "has_image_input", "payload": {"messages": [{"role": "user", "content": "plain text"}]}},
        {"op": "has_image_input", "payload": {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:..."}}]}]}},
        {"op": "has_image_input", "payload": {"messages": [{"role": "user", "content": [{"type": "text_without_image", "text": "hi"}]}]}},  # UB-173c
        {"op": "has_image_input", "payload": {"messages": []}},
        # provider_payload
        {
            "op": "provider_payload",
            "provider": "groq",
            "stream": True,
            "payload": {
                "model": "auto",
                "messages": [{"role": "user", "content": "hi"}],
                "temperature": 0.4,
                "frequency_penalty": 0.2,
                "stream_options": {"include_usage": True},
                "vendor_secret": "drop_me",
                "tools": [{"type": "function", "function": {"name": "web_search"}}, {"type": "retrieval"}],
                "tool_choice": "auto",
            },
        },
        {
            "op": "provider_payload",
            "provider": "gemini",
            "stream": False,
            "payload": {
                "model": "gemini-flash",
                "messages": [{"role": "user", "content": "hi"}],
                "frequency_penalty": 0.5,
                "presence_penalty": 0.5,
                "stream_options": {"include_usage": True},
                "tools": [{"type": "non_fn"}],
                "tool_choice": "auto",
                "parallel_tool_calls": True,
            },  # UB-173b
        },
        {
            "op": "provider_payload",
            "provider": "openai",
            "stream": False,
            "payload": {"messages": [], "tools": "not-a-list", "tool_choice": "none"},
        },
        # cascade_deadline_s
        {"op": "cascade_deadline_s", "explicit": 2.5, "env_raw": "9"},
        {"op": "cascade_deadline_s", "explicit": -1.0, "env_raw": "8.5"},
        {"op": "cascade_deadline_s", "explicit": None, "env_raw": ""},
        {"op": "cascade_deadline_s", "explicit": None, "env_raw": "bad"},
        {"op": "cascade_deadline_s", "explicit": 0.0, "env_raw": "0"},
        # resolve_candidate_models (composing free_route_policy + catalog + paid + unsupported)
        {
            "op": "resolve_candidate_models",
            "provider": "groq",
            "base_url": groq_base,
            "api_key": groq_key,
            "salt": salt,
            "policy_raw": policy_raw,
            "client_model": "gemma-9b",
            "vision": False,
            "slot": {"preferred_model": "qwen-32b", "unsupported_models": []},
            "paid_models": [],
            "now_utc": 1700000000.0,
            "now_mono": 100.0,
        },
        {
            "op": "resolve_candidate_models",
            "provider": "groq",
            "base_url": groq_base,
            "api_key": groq_key,
            "salt": salt,
            "policy_raw": policy_raw,
            "client_model": "auto",
            "vision": False,
            "slot": {"preferred_model": "qwen-32b", "unsupported_models": ["gemma-9b"]},
            "paid_models": [{"provider": "groq", "model": "llama-3.3-70b"}],
            "now_utc": 1700000000.0,
            "now_mono": 100.0,
        },
        {
            "op": "resolve_candidate_models",
            "provider": "gemini",
            "base_url": gem_base,
            "api_key": gem_key,
            "salt": salt,
            "policy_raw": policy_raw,
            "client_model": "auto",
            "vision": True,
            "slot": None,
            "paid_models": [],
            "now_utc": 1700000000.0,
            "now_mono": 100.0,
        },
        # openrouter requires fresh catalog_identity + discovered_models
        {
            "op": "resolve_candidate_models",
            "provider": "openrouter",
            "base_url": or_base,
            "api_key": or_key,
            "salt": salt,
            "policy_raw": policy_raw,
            "client_model": "m3:free",
            "vision": False,
            "slot": {"match_identity": True, "catalog_valid_until": 500.0, "discovered_models": ["m2:free", "m3:free"], "unsupported_models": []},
            "paid_models": [],
            "now_utc": 1700000000.0,
            "now_mono": 100.0,
        },
        {
            "op": "resolve_candidate_models",
            "provider": "openrouter",
            "base_url": or_base,
            "api_key": or_key,
            "salt": salt,
            "policy_raw": policy_raw,
            "client_model": "m3:free",
            "vision": False,
            "slot": {"match_identity": True, "catalog_valid_until": 50.0, "discovered_models": ["m2:free", "m3:free"], "unsupported_models": []},
            "paid_models": [],
            "now_utc": 1700000000.0,
            "now_mono": 100.0,
        },
        # classify_cascade_step (composing response_guard.is_degenerate_repetition)
        {"op": "classify_cascade_step", "status_code": 200, "data": {"choices": [{"message": {"content": "A clear helpful answer."}}]}},
        {"op": "classify_cascade_step", "status_code": 200, "data": {"choices": [{"message": {"content": " ".join(["hello"] * 40)}}]}},
        {"op": "classify_cascade_step", "status_code": 402, "data": {}},
        {"op": "classify_cascade_step", "status_code": 404, "data": {}},
        {"op": "classify_cascade_step", "status_code": 429, "data": {}},
        {"op": "classify_cascade_step", "status_code": 401, "data": {}},
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

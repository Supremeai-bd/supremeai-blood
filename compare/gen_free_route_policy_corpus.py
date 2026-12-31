"""Deterministic corpus generator for `free_route_policy` parity."""

from __future__ import annotations

import hmac
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "free_route_policy.txt"
HMAC_KEY = "0123456789abcdef" * 4
HMAC_KEY_UPPER = "0123456789ABCDEF" * 4


def _tag(provider: str, base_url: str, api_key: str, key_hex: str = HMAC_KEY) -> str:
    payload = json.dumps([provider, base_url.rstrip("/"), api_key], separators=(",", ":")).encode("utf-8")
    return hmac.digest(bytes.fromhex(key_hex), b"supremeai:free-route:v1\x00" + payload, "sha256").hex()


def main() -> None:
    ops: list[dict] = []

    # 1. https_base cases (including UB-086(a) uppercase scheme)
    urls = [
        "https://openrouter.ai/api/v1",
        "https://openrouter.ai/api/v1/",
        "https://openrouter.ai/api/v1///",
        "HTTPS://API.Example.com/v1/",
        "https://api.example.com:8443/v1",
        "https://[::1]:8443/v1/",
        "http://openrouter.ai/api/v1",
        "ftp://openrouter.ai/api/v1",
        "openrouter.ai/api/v1",
        "https://",
        "https:///path",
        "https://user@openrouter.ai/api/v1",
        "https://user:pass@openrouter.ai/api/v1",
        "https://openrouter.ai/api/v1?a=1",
        "https://openrouter.ai/api/v1#top",
        "https://openrouter.ai:notport/api/v1",
        "https://:443/api",
        "",
    ]
    for u in urls:
        ops.append({"op": "https_base", "url": u})

    # 2. credential_identity cases (valid, upper hex key, unicode api_key -> ensure_ascii=True, invalid key/url)
    for prov, base, key, hkey in [
        ("openrouter", "https://openrouter.ai/api/v1/", "sk-or-1", HMAC_KEY),
        ("openrouter", "https://openrouter.ai/api/v1", "sk-or-1", HMAC_KEY_UPPER),
        ("groq", "https://api.groq.com/openai/v1", "gsk-বাংলা-🔑", HMAC_KEY),
        ("kilo", "HTTPS://KILO.Example/v1/", "kilo-key", HMAC_KEY),
        ("openrouter", "https://openrouter.ai/api/v1", "", HMAC_KEY),
        ("openrouter", "https://openrouter.ai/api/v1", "sk-1", ""),
        ("openrouter", "https://openrouter.ai/api/v1", "sk-1", "deadbeef"),
        ("openrouter", "https://openrouter.ai/api/v1", "sk-1", "z" * 64),
        ("openrouter", "http://openrouter.ai/api/v1", "sk-1", HMAC_KEY),
    ]:
        ops.append({
            "op": "credential_identity",
            "provider": prov,
            "base_url": base,
            "api_key": key,
            "hmac_key_hex": hkey,
        })

    # Precompute valid tags for rich policy fixtures
    or_tag = _tag("openrouter", "https://openrouter.ai/api/v1", "sk-or-1")
    kilo_tag = _tag("kilo", "https://api.kilo.ai/v1", "sk-kilo-1")
    groq_tag = _tag("groq", "https://api.groq.com/openai/v1", "gsk-1")
    cw_tag = _tag("claude_web", "https://relay.example.com", "cookie-cw")
    gw_tag = _tag("gemini_v0_web", "https://relay.example.com", "cookie-gw")

    # 3. Policy structural & semantic validation (`count_policy_entries`)
    # 2026-01-01T00:00:00+00:00 = 1767225600.0
    valid_or = {
        "provider": "openrouter",
        "base_url": "https://openrouter.ai/api/v1/",
        "key_hmac_sha256": or_tag,
        "expires_at": "2026-01-01T00:00:00+00:00",
        "models": ["qwen/qwen3:free", "meta/llama-4:free", "qwen/qwen3:free"],
        "vision_models": ["qwen/qwen3:free"],
    }
    valid_groq = {
        "provider": "groq",
        "base_url": "https://api.groq.com/openai/v1",
        "key_hmac_sha256": groq_tag,
        "expires_at": "2026-01-01T06:00:00+06:00",  # exact same UTC instant 1767225600.0!
        "models": ["llama-3.3-70b-versatile"],
    }
    valid_cw = {
        "provider": "claude_web",
        "base_url": "https://relay.example.com",
        "key_hmac_sha256": cw_tag,
        "expires_at": "2026-01-02T00:00:00Z",
        "models": ["duck-claude"],
        "evidence": {"engine": "duck", "state": "OK", "observed_at": "2026-01-01T00:00:00Z"},
    }
    bad_ev_cw = {
        "provider": "claude_web",
        "base_url": "https://relay.example.com",
        "key_hmac_sha256": cw_tag,
        "expires_at": "2026-01-02T00:00:00Z",
        "models": ["duck-claude"],
        "evidence": {"engine": "gemini-web", "state": "OK", "observed_at": "2026-01-01T00:00:00Z"},
    }
    expired_ev_gw = {
        "provider": "gemini_v0_web",
        "base_url": "https://relay.example.com",
        "key_hmac_sha256": gw_tag,
        "expires_at": "2026-01-02T00:00:00Z",
        "models": ["gemini-web"],
        "evidence": {"engine": "gemini-web", "state": "EXPIRED", "observed_at": "2026-01-01T00:00:00Z"},
    }
    naive_ev_gw = {
        "provider": "gemini_v0_web",
        "base_url": "https://relay.example.com",
        "key_hmac_sha256": gw_tag,
        "expires_at": "2026-01-02T00:00:00Z",
        "models": ["gemini-web"],
        "evidence": {"engine": "gemini-web", "state": "OK", "observed_at": "2026-01-01T00:00:00"},
    }

    policy_tests = [
        "", "not-json", "{}", "[123]",
        json.dumps([valid_or, valid_groq, valid_cw]),
        # Partial drop: bad web evidence drops ONLY that entry, keeps valid_or!
        json.dumps([valid_or, bad_ev_cw, expired_ev_gw, naive_ev_gw]),
        # UB-086(c): dropped bad_ev_cw first, then valid_cw with SAME identity -> accepted!
        json.dumps([bad_ev_cw, valid_cw]),
        # Duplicate valid identity -> entire policy rejected (0)!
        json.dumps([valid_or, valid_or]),
        # Structural rejections (entire policy -> 0):
        json.dumps([{**valid_or, "provider": "OpenRouter"}]),
        json.dumps([{**valid_or, "key_hmac_sha256": or_tag.upper()}]),
        json.dumps([{**valid_or, "base_url": "http://openrouter.ai/api/v1"}]),
        json.dumps([{**valid_or, "expires_at": "2026-01-01T00:00:00"}]),  # naive expiry
        json.dumps([{**valid_or, "models": []}]),
        json.dumps([{**valid_or, "models": [" openrouter/foo:free"]}]),
        json.dumps([{**valid_or, "models": ["openrouter/free"]}]),  # excluded
        json.dumps([{**valid_or, "models": ["openai/gpt-4o"]}]),    # catalog_required missing :free
        json.dumps([{**valid_or, "vision_models": ["not-in-models:free"]}]),
        json.dumps([{**valid_groq, "vision_models": ["llama-3.3-70b-versatile"]}]),  # groq not vision provider
        json.dumps([{**valid_cw, "evidence": None}]),  # missing evidence drops entry only -> 0
        # Leap year date check (2024-02-29 valid vs 2025-02-29 invalid)
        json.dumps([{**valid_groq, "expires_at": "2024-02-29T12:30:45.500000-05:00"}]),
        json.dumps([{**valid_groq, "expires_at": "2025-02-29T12:30:45+00:00"}]),
        # Kilo requires :free
        json.dumps([{
            "provider": "kilo",
            "base_url": "https://api.kilo.ai/v1",
            "key_hmac_sha256": kilo_tag,
            "expires_at": "2026-01-01T00:00:00Z",
            "models": ["kilo/small:free"],
        }]),
        json.dumps([{
            "provider": "kilo",
            "base_url": "https://api.kilo.ai/v1",
            "key_hmac_sha256": kilo_tag,
            "expires_at": "2026-01-01T00:00:00Z",
            "models": ["kilo-auto/free"],  # excluded!
        }]),
    ]
    for p in policy_tests:
        ops.append({"op": "count_policy_entries", "raw_policy": p})

    # 4. approved_route full matrix (expiry boundary, timezone offset, vision, web-slot age boundary & future)
    full_policy = json.dumps([valid_or, valid_groq, valid_cw, expired_ev_gw], separators=(",", ":"))
    route_cases = [
        # OpenRouter standard & vision + expiry boundary (1767225600.0)
        (full_policy, HMAC_KEY, 1767225599.0, "openrouter", "https://openrouter.ai/api/v1/", "sk-or-1", False),
        (full_policy, HMAC_KEY, 1767225599.0, "openrouter", "https://openrouter.ai/api/v1", "sk-or-1", True),
        (full_policy, HMAC_KEY, 1767225600.0, "openrouter", "https://openrouter.ai/api/v1", "sk-or-1", False),
        (full_policy, HMAC_KEY, 1767225599.0, "openrouter", "https://openrouter.ai/api/v1", "wrong-key", False),
        # Groq with +06:00 offset (expires at 1767225600.0 UTC); vision=True fails (empty vision_models)
        (full_policy, HMAC_KEY, 1767225599.0, "groq", "https://api.groq.com/openai/v1/", "gsk-1", False),
        (full_policy, HMAC_KEY, 1767225599.0, "groq", "https://api.groq.com/openai/v1", "gsk-1", True),
        (full_policy, HMAC_KEY, 1767225600.0, "groq", "https://api.groq.com/openai/v1", "gsk-1", False),
        # Web slot `claude_web`: observed_at = 1767225600.0, expires = 1767312000.0
        # UB-086(b): exact 6h boundary 1767247200.0 -> APPROVED; +1s -> REJECTED; future observed_at -> APPROVED!
        (full_policy, HMAC_KEY, 1767225600.0, "claude_web", "https://relay.example.com", "cookie-cw", False),
        (full_policy, HMAC_KEY, 1767247200.0, "claude_web", "https://relay.example.com", "cookie-cw", False),
        (full_policy, HMAC_KEY, 1767247201.0, "claude_web", "https://relay.example.com", "cookie-cw", False),
        (full_policy, HMAC_KEY, 1767000000.0, "claude_web", "https://relay.example.com", "cookie-cw", False),
        # Dropped web slot `gemini_v0_web` -> None
        (full_policy, HMAC_KEY, 1767225600.0, "gemini_v0_web", "https://relay.example.com", "cookie-gw", False),
        # Empty policy / bad hmac key
        ("", HMAC_KEY, 1767225599.0, "openrouter", "https://openrouter.ai/api/v1", "sk-or-1", False),
        (full_policy, "bad", 1767225599.0, "openrouter", "https://openrouter.ai/api/v1", "sk-or-1", False),
        # UB-086(c): dropped entry followed by valid entry with same identity
        (json.dumps([bad_ev_cw, valid_cw]), HMAC_KEY, 1767225600.0, "claude_web", "https://relay.example.com", "cookie-cw", False),
    ]
    for raw_p, hk, now, prov, base, key, vis in route_cases:
        ops.append({
            "op": "approved_route",
            "raw_policy": raw_p,
            "hmac_key_hex": hk,
            "now_epoch": now,
            "provider": prov,
            "base_url": base,
            "api_key": key,
            "vision": vis,
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

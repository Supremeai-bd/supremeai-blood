#!/usr/bin/env python3
"""Deterministic corpus generator for M25 `web_engines` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "web_engines.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. normalize_web_base_url (quotes, whitespace, doubled schemes, suffixes, UB-118c)
    for raw in [
        "",
        "   ",
        "\"'   '\"",
        "\"https://relay.example.com/v1/chat/completions/\"",
        "'https://relay.example.com/V1/CHAT/COMPLETIONS'",
        "https://relay.example.com/chat/completions?foo=bar",
        "https://relay.example.com/v1/",
        "https://https://relay.example.com/v1/chat/completions",
        "HTTPS://HTTP://relay.example.com/api/",
        "http://https://relay.example.com",
        "http://http://relay.example.com/",
        "relay.example.com:8788/v1/chat/completions",
        "localhost:8788/chat/completions",
        "LOCALHOST:8788",
        "127.0.0.1:8788",
        "localhost.evil.com/api",
        "https://relay.example.com /api /v1",
        "https://relay.example.com/v1/chat/completions#frag",
        "ftp://relay.example.com/api",
        "https://[::1]:8788/v1/chat/completions",
    ]:
        rows.append({"op": "normalize", "raw": raw})

    # 2. resolve_transport precedence, rejections, production/staging guard, UB-118a/b
    for env in [
        {},
        {"ENV": "production"},
        {"ENV": "staging"},
        {"ENVIRONMENT": "PRODUCTION"},
        # UB-118(a): whitespace ENV shadows ENVIRONMENT=production!
        {"ENV": "   ", "ENVIRONMENT": "production"},
        {"ENV": "", "ENVIRONMENT": "staging"},
        {"GHOST_TOWER_URL": "https://tower.ex.com/v1/chat/completions", "STEALTH_WEBHOOK_URL": "https://stealth.ex.com"},
        {"WEB_SESSION_URL": "https://ws.ex.com/v1", "STEALTH_WEBHOOK_URL": "https://stealth.ex.com"},
        {"SUPREMEAI_WEB_RELAY_URL": "relay.ex.com:8788"},
        {"STEALTH_WEBHOOK_URL": "http://127.0.0.1:9999/"},
        {"UPSTREAM_WEBHOOK_URL": "https://up.ex.com/chat/completions"},
        # Rejections skipped in favor of next valid env
        {
            "GHOST_TOWER_URL": "https://bad.ex.com/health",
            "WEB_SESSION_URL": "https://bad2.ex.com/models/",
            "SUPREMEAI_WEB_RELAY_URL": "ftp://bad3.ex.com/api",
            "STEALTH_WEBHOOK_URL": "https:///no-host",
            "UPSTREAM_WEBHOOK_URL": "\"''\"",
        },
        {
            "GHOST_TOWER_URL": "https://bad.ex.com/HEALTH",
            "WEB_SESSION_URL": "\"   \"",
            "STEALTH_WEBHOOK_URL": "https://good.ex.com/v1",
        },
        {
            "GHOST_TOWER_URL": "https://bad.ex.com/models",
            "ENVIRONMENT": "production",
        },
        # UB-118(b): malformed IPv6 raises ValueError in upstream Python
        {"GHOST_TOWER_URL": "https://[::1/api", "STEALTH_WEBHOOK_URL": "https://good.ex.com"},
        {"GHOST_TOWER_URL": "ftp://[::1/api"},
        # Valid IPv6 relay URL
        {"GHOST_TOWER_URL": "https://[::1]:8788/v1"},
        # Non-scheme / broken scheme
        {"GHOST_TOWER_URL": "://no-scheme.ex.com"},
    ]:
        rows.append({"op": "resolve", "env": env})

    # 3. transport_report
    rows.append({"op": "report", "env": {}})
    rows.append({"op": "report", "env": {"GHOST_TOWER_URL": "https://bad.ex.com/health", "STEALTH_WEBHOOK_URL": "https://good.ex.com"}})
    rows.append({"op": "report", "env": {"ENV": "production"}})
    rows.append({"op": "report", "env": {"GHOST_TOWER_URL": "https://[::1/api"}})

    # 4. provider_config & provider_configs & is_web_engine & engines_requiring_cookie
    env_ok = {"STEALTH_WEBHOOK_URL": "https://relay.ex.com/v1/chat/completions"}
    for p in ["claude_web", "chatgpt_web", "gemini_v0_web", "ghost_gemini", "web_session", "groq", "groq_cerebras", ""]:
        rows.append({"op": "provider_config", "provider": p, "env": env_ok})
        rows.append({"op": "is_web_engine", "provider": p})
    rows.append({"op": "provider_configs", "env": env_ok})
    rows.append({"op": "provider_configs", "env": {"ENV": "production"}})
    rows.append({"op": "cookie_engines"})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

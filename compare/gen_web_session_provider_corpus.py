#!/usr/bin/env python3
"""Generate deterministic parity corpus for M52 web_session_provider."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "web_session_provider.txt"

ops: list[dict] = []

# 1. Fleet cookie hydration + legacy env fallback + quirks (empty sso-token, random openai cookie, split chatgpt token)
ops.append({
    "op": "load",
    "fleet_ok": True,
    "cookies": [
        {"domain": ".google.com", "name": "__Secure-1PSID", "value": "g1"},
        {"domain": ".google.com", "name": "SID", "value": "g2"},
        {"domain": ".chatgpt.com", "name": "__Secure-next-auth.session-token.0", "value": "part0."},
        {"domain": ".chatgpt.com", "name": "__Secure-next-auth.session-token.1", "value": "part1"},
        {"domain": ".perplexity.ai", "name": "__Secure-next-auth.session-token", "value": "px1"},
        {"domain": ".x.ai", "name": "sso", "value": "grok-sso"},
        {"domain": ".x.ai", "name": "sso-token", "value": ""},  # empty sso-token wins via dict.get!
    ],
    "env": {"GEMINI_SESSION_COOKIE": "ignored-already-hydrated", "CLAUDE_COOKIE": "  claude-tok  "},
})
# Random openai tracking cookie still hydrates chatgpt account (upstream quirk)
ops.append({
    "op": "load",
    "fleet_ok": True,
    "cookies": [
        {"domain": "platform.openai.com", "name": "_ga", "value": "123"},
        {"domain": ".google.com", "name": "OTHER", "value": "nope"},
    ],
    "env": {"GEMINI_WEB_TOKEN": "gem-legacy", "CHATGPT_TOKEN": "unused"},
})
ops.append({"op": "load", "fleet_ok": False, "cookies": [], "env": {"CLAUDE_WEB_KEY": "ck1", "CHATGPT_WEB_TOKEN": "gt1"}})

# 2. Account lifecycle, EWMA, health thresholds (<30 -> 300s cooldown), sliding window boundary, captcha
ops.append({"op": "new"})
ops.append({"op": "add", "provider": "gemini", "token": "t1", "label": "gem-a"})
ops.append({"op": "add", "provider": "chatgpt", "token": "t2", "label": "gpt-a"})
ops.append({"op": "add", "provider": "grok", "token": "t3", "label": ""})
ops.append({"op": "candidate", "now": 1000.0})  # gemini has lowest baseline latency (300ms)
ops.append({"op": "success", "idx": 0, "now": 1000.0, "latency_ms": 900.0})  # ewma=480 -> grok (350) now wins!
ops.append({"op": "candidate", "now": 1001.0})
ops.append({"op": "candidate", "now": 1001.0, "provider": "chatgpt"})
ops.append({"op": "injury", "idx": 2, "now": 1005.0, "status_code": 500, "cooldown_seconds": 30.0, "latency_ms": 200.0})
ops.append({"op": "status", "now": 1010.0})
ops.append({"op": "status", "now": 1035.0})  # exact cooldown boundary: 1035 < 1035 is False -> available!
# Push health below 30 -> 300s cooldown floor
for step in range(4):
    ops.append({"op": "injury", "idx": 1, "now": 2000.0 + step, "status_code": 429, "cooldown_seconds": 10.0})
ops.append({"op": "status", "now": 2100.0})
ops.append({"op": "rate_limited", "idx": 0, "now": 2100.0})
ops.append({"op": "captcha", "idx": 0, "now": 2200.0})
ops.append({"op": "status", "now": 99999.0})  # captcha stays unavailable forever

# Sliding window cap (grok cap=20, window=3600s) + exact cutoff check
ops.append({"op": "new"})
ops.append({"op": "add", "provider": "grok", "token": "t", "label": "grok-win"})
for k in range(20):
    ops.append({"op": "success", "idx": 0, "now": 5000.0 + k, "latency_ms": 0.0})
ops.append({"op": "candidate", "now": 8600.0})  # 5000.0 < 8600.0 - 3600.0 (5000.0) is False -> still capped!
ops.append({"op": "candidate", "now": 8600.1})  # 5000.0 < 5000.1 -> pruned -> available!

# 3. Captcha response & headers
for code, body in [
    (200, "Normal assistant response"),
    (200, "Cloudflare protects web apps"),
    (302, "Redirect to cloudflare challenge"),
    (307, "verify you are human"),
    (403, "Security Check required"),
    (429, "Too many requests"),
    (503, "Turnstile widget"),
]:
    ops.append({"op": "is_captcha", "status_code": code, "body": body})

for svc in ["gemini", "chatgpt", "claude", "grok", "perplexity", "custom"]:
    ops.append({"op": "headers", "service": svc})

# 4. forward_web_chat decision matrix
ops.append({"op": "new"})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "timeout", "payload": {"messages": [{"role": "user", "content": "hi"}]}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "error", "payload": {"messages": [{"role": "user", "content": "hi"}]}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "ok", "relay_status": 200, "relay_body": "{\"reply\":\"hello from relay\"}", "payload": {"model": "supreme-spark"}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "ok", "relay_status": 200, "relay_body": "plain text reply", "payload": {}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "ok", "relay_status": 200, "relay_body": "{\"choices\":[{\"message\":{\"content\":\"openai\"}}]}", "payload": {"model": "m1"}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "ok", "relay_status": 403, "relay_body": "Cloudflare challenge", "payload": {"messages": [{"role": "user", "content": "hi"}]}})
ops.append({"op": "add", "provider": "gemini", "token": "tok", "label": "gem-1"})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": True, "relay_outcome": "ok", "relay_status": 200, "relay_body": "Here is how reCAPTCHA works", "payload": {"messages": [{"role": "user", "content": "explain"}]}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": False, "payload": {"messages": [{"role": "system", "content": "sys"}]}})
ops.append({"op": "forward", "now": 1000.0, "has_webhook": False, "payload": {"prompt": "direct prompt"}})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

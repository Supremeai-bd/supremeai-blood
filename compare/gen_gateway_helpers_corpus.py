#!/usr/bin/env python3
"""Deterministic corpus generator for M32 `gateway_helpers` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "gateway_helpers.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. branding (all 18 hints, UB-126a ULTRA_MARKERS + ENGINE_HINTS order + unknown channel coercion)
    for cands in [
        ["gemini-2.5-flash"],
        ["google-gpt-4"],  # UB-126a: dict order matches google->ge before gpt->gp!
        ["duckduckgo"],
        ["pollinations-flux"],
        ["xai-grok-3"],
        ["chatgpt-4o"],
        ["anthropic-sonnet"],
        ["perplexity-sonar"],
        ["deepseek-r1"],
        ["groq-fast"],
        ["mistral-large"],
        ["", "unknown-engine"],
    ]:
        rows.append({"op": "engine_hint", "candidates": cands})

    for ch, prov, model, paid in [
        ("w", "gemini", "gemini-2.5-pro", False),
        ("a", "groq", "llama-3.1-production", False),  # UB-126a: "pro" inside "production" -> Ultra!
        ("a", "openai", "gpt-4o10-mini", False),       # UB-126a: "o1" inside "4o10" -> Ultra!
        ("a", "anthropic", "claude-3-haiku", True),
        ("a", "anthropic", "claude-3-haiku", False),
        ("x", "deepseek", "deepseek-chat", True),      # unknown channel coerces to "w" -> Turbo
    ]:
        rows.append({"op": "build_brand", "channel": ch, "provider": prov, "model": model, "paid": paid})

    # 2. openai_input (UB-126b: accepts "" and [""], rejects [], None, int, mixed list)
    for inp in [
        "hello",
        "",              # UB-126b!
        [""],            # UB-126b!
        ["a", "b"],
        [],
        None,
        42,
        ["ok", 1],
        {"text": "no"},
    ]:
        rows.append({"op": "normalize_inputs", "inputs": inp})

    # 3. fallback_errors (UB-127a: limit=-1, True->"True", 0 dropped, Unicode alnum, stream/nonstream, extract_choice)
    for provs, lim in [
        (["groq", "gemini-2", "bad space", "ok_1", "a/b"], 12),
        (["groq", True, False, 0, 7, None, "বাংলা", "café", "gemini"], 12),  # UB-127a!
        (["a", "b", "c", "d"], 2),
        (["a", "b", "c", "d"], 0),
        (["a", "b", "c", "d"], -1),  # UB-127a: drops only last!
        (["a", "b", "c", "d"], -10),
    ]:
        rows.append({"op": "sanitize_tried", "providers": provs, "limit": lim})

    rows.append({"op": "stream_fail", "started": True, "stream_quota_err": "quota", "last_stream_err": "err", "tried": ["groq"]})
    rows.append({"op": "stream_fail", "started": False, "stream_quota_err": "Quota hit", "last_stream_err": "other", "tried": ["groq", "bad!"]})
    rows.append({"op": "stream_fail", "started": False, "stream_quota_err": "", "last_stream_err": "   ", "tried": ["groq"]})
    rows.append({"op": "stream_fail", "started": False, "stream_quota_err": "", "last_stream_err": "Rate limited", "tried": ["bad!"]})

    rows.append({"op": "nonstream_fail", "has_image": True, "saw_429": True, "tried": ["vision_1", "vision-2"], "relay_failure_detail": ""})
    rows.append({"op": "nonstream_fail", "has_image": False, "saw_429": True, "tried": ["groq"], "relay_failure_detail": "502 bad gateway"})
    rows.append({"op": "nonstream_fail", "has_image": True, "saw_429": False, "tried": [], "relay_failure_detail": "timeout"})

    for data in [
        {"choices": [{"message": {"content": "hello"}}]},
        {"choices": [{"message": {"content": None}}]},
        {"choices": [{"message": {"content": 0}}]},      # UB-127a: 0 or "" -> ""
        {"choices": [{"message": {"content": 123}}]},    # UB-127a: str(123) -> "123"
        {"choices": [{"text": "legacy completion"}]},
        {"choices": [{"text": None}]},
        {"choices": []},
        {"choices": ["not_dict"]},
        {},
    ]:
        rows.append({"op": "extract_choice", "data": data})

    # 4. logging_ring (bounded deque overflow, level/search filters, UB-127b limit=0 & limit=-1)
    rows.append({"op": "ring_new", "maxlen": 3})
    rows.append({"op": "ring_emit", "created_ms": 1700000001000, "level": "INFO", "name": "gateway.http", "message": "Started request", "rand_hex4": "aa01"})
    rows.append({"op": "ring_emit", "created_ms": 1700000002000, "level": "ERROR", "name": "gateway.auth", "message": "Invalid key", "rand_hex4": "bb02"})
    rows.append({"op": "ring_emit", "created_ms": 1700000003000, "level": "WARNING", "name": "gateway.cache", "message": "Redis MISS", "rand_hex4": "cc03"})
    # 4th emit evicts 1st ("aa01")!
    rows.append({"op": "ring_emit", "created_ms": 1700000004000, "level": "INFO", "name": "gateway.router", "message": "Routed to Groq", "rand_hex4": "dd04"})
    rows.append({"op": "ring_get", "limit": 2, "level": "", "search": ""})
    rows.append({"op": "ring_get", "limit": 10, "level": "error", "search": ""})
    rows.append({"op": "ring_get", "limit": 10, "level": "", "search": "GATEWAY.CACHE"})
    rows.append({"op": "ring_get", "limit": 10, "level": "", "search": "groq"})
    # UB-127b: limit=0 returns ALL buffered items; limit=-1 skips first!
    rows.append({"op": "ring_get", "limit": 0, "level": "", "search": ""})
    rows.append({"op": "ring_get", "limit": -1, "level": "", "search": ""})
    rows.append({"op": "ring_get", "limit": -5, "level": "", "search": ""})
    # maxlen=0 stays empty
    rows.append({"op": "ring_new", "maxlen": 0})
    rows.append({"op": "ring_emit", "created_ms": 1700000005000, "level": "INFO", "name": "gw", "message": "dropped", "rand_hex4": "ee05"})
    rows.append({"op": "ring_get", "limit": 10, "level": "", "search": ""})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

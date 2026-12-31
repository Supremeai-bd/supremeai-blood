#!/usr/bin/env python3
"""Deterministic corpus generator for M31 `gateway_caches` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "gateway_caches.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. MultiTierResponseCache.is_cacheable (incl. UB-124a/b)
    for body, headers in [
        ({"temperature": 0}, None),
        ({"temperature": 0.0, "stream": False}, {}),
        ({"temperature": 0, "stream": True}, None),
        ({"temperature": 0.2}, None),
        ({}, None),
        ({"temperature": None}, None),
        # UB-124(a): float(False)==0.0 -> cacheable; "0.0" -> cacheable; invalid -> ValueError/TypeError
        ({"temperature": False}, None),
        ({"temperature": True}, None),
        ({"temperature": "0"}, None),
        ({"temperature": "zero"}, None),
        ({"temperature": []}, None),
        # UB-124(b): lowercase cache-control honored, capitalized Cache-Control IGNORED!
        ({"temperature": 0}, {"cache-control": "no-cache"}),
        ({"temperature": 0}, {"cache-control": "private, NO-STORE"}),
        ({"temperature": 0}, {"Cache-Control": "no-store"}),
        ({"temperature": 0}, {"cache-control": "max-age=60"}),
    ]:
        rows.append({"op": "rc_is_cacheable", "body": body, "headers": headers})

    # 2. MultiTierResponseCache.build_key (sorted keys, Unicode, defaults, UB-124c ignores tools)
    rows.append({"op": "rc_build_key", "body": {}})
    rows.append({"op": "rc_build_key", "body": {"model": "supreme-spark", "messages": [{"content": "হ্যালো", "role": "user"}], "tools": ["a"]}})
    rows.append({"op": "rc_build_key", "body": {"model": "supreme-spark", "messages": [{"role": "user", "content": "হ্যালো"}], "tools": ["b"], "max_tokens": 50}})
    rows.append({"op": "rc_build_key", "body": {"model": "m", "messages": [{"role": "user", "content": "a\"b\\c\n\t"}]}})

    # 3. L1 LRU eviction, hit promotion, expiry boundary (expires_at > now), stats + Redis cluster discovery
    rows.append({"op": "rc_new", "max_l1_size": 2, "ttl_seconds": 100})
    rows.append({"op": "rc_stats", "env": {}})
    rows.append({"op": "rc_set", "key": "k1", "value": "v1", "now": 10.0})
    rows.append({"op": "rc_set", "key": "k2", "value": "v2", "ttl": 50, "now": 20.0})
    # Promote k1 to MRU, then insert k3 -> evicts k2!
    rows.append({"op": "rc_get", "key": "k1", "now": 30.0})
    rows.append({"op": "rc_set", "key": "k3", "value": "v3", "now": 40.0})
    rows.append({"op": "rc_get", "key": "k2", "now": 45.0})
    # Exact expiry boundary for k1 (expires_at = 110.0): hit at 109.9, expired at 110.0!
    rows.append({"op": "rc_get", "key": "k1", "now": 109.9})
    rows.append({"op": "rc_get", "key": "k1", "now": 110.0})
    rows.append(
        {
            "op": "rc_stats",
            "env": {
                "UPSTASH_REDIS_REST_URL": "https://r1.upstash.io/",
                "UPSTASH_REDIS_REST_TOKEN": "12345678",
                "UPSTASH_REDIS_SECONDARY_REST_URL": "httpX://odd.upstash.io",  # UB-124d
                "UPSTASH_REDIS_SECONDARY_REST_TOKEN": "abcdefgh",
                "UPSTASH_REDIS_TERTIARY_REST_URL": "https://short.tok",
                "UPSTASH_REDIS_TERTIARY_REST_TOKEN": "1234567",  # too short (< 8)
            },
        }
    )

    # 4. ttl_cache (UB-125a max_entries=0 crash, overwrite-at-cap evicts oldest, exact > ttl expiry)
    rows.append({"op": "ttl_reset"})
    rows.append({"op": "ttl_put", "max_entries": 0, "key": "x", "value": "vx", "now": 1.0})
    rows.append({"op": "ttl_put", "max_entries": 2, "key": "a", "value": "va", "now": 10.0})
    rows.append({"op": "ttl_put", "max_entries": 2, "key": "b", "value": "vb", "now": 20.0})
    # Exact boundary: now - stored_at == 15.0 is NOT > 15.0 -> hit! 15.001 -> miss!
    rows.append({"op": "ttl_get", "ttl_seconds": 15.0, "key": "a", "now": 25.0})
    # UB-125(a): updating existing key "b" at max_entries=2 evicts oldest ("a")!
    rows.append({"op": "ttl_put", "max_entries": 2, "key": "b", "value": "vb2", "now": 26.0})
    rows.append({"op": "ttl_get", "ttl_seconds": 100.0, "key": "a", "now": 27.0})
    rows.append({"op": "ttl_get", "ttl_seconds": 10.0, "key": "b", "now": 36.0})
    rows.append({"op": "ttl_get", "ttl_seconds": 10.0, "key": "b", "now": 36.1})

    # 5. image_cache (cache_enabled, UB-125b collision, PromptImageCache LRU, empty put ignored, max_entries clamp)
    for val in ["", "0", "false", "1", "true", " YES ", "On"]:
        rows.append({"op": "img_enabled", "env": {"SUPREMEAI_IMAGE_CACHE_ENABLED": val}})
    # UB-125(b): collision!
    rows.append({"op": "img_key", "prompt": "2|x", "model": "a", "count": 1})
    rows.append({"op": "img_key", "prompt": "x", "model": "a|1", "count": 2})

    rows.append({"op": "img_new", "max_entries": 0})  # clamps to 1
    rows.append({"op": "img_stats"})
    rows.append({"op": "img_new", "max_entries": 2})
    rows.append({"op": "img_put", "key": "empty", "images": []})  # ignored
    rows.append({"op": "img_put", "key": "k1", "images": ["b64_1"]})
    rows.append({"op": "img_put", "key": "k2", "images": ["b64_2a", "b64_2b"]})
    rows.append({"op": "img_get", "key": "k1"})  # promotes k1
    rows.append({"op": "img_put", "key": "k3", "images": ["b64_3"]})  # evicts k2
    rows.append({"op": "img_get", "key": "k2"})  # miss
    rows.append({"op": "img_stats"})
    rows.append({"op": "img_clear"})
    rows.append({"op": "img_stats"})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

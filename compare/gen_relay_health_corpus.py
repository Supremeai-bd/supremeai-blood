#!/usr/bin/env python3
"""Deterministic corpus generator for M23 `relay_health` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "relay_health.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. URL key & mask_host edge cases (incl. UB-116a IPv6 & UB-116b port 0)
    for url in [
        "https://relay.example.com/api/chat",
        "HTTPS://Relay.Example.COM/api/chat",
        "https://relay.example.com",
        "http://relay.example.com:8788/v1/chat?k=1#frag",
        "relay.example.com/path",
        "127.0.0.1:8788/v1",
        "http://user:pass@relay.example.com:8080/a",
        "http://a@b@relay.example.com:8080/p",
        "http://host:0/chat",
        "https://host:0/chat",
        "http://host:/chat",
        "http://host:65535/chat",
        "http://host:65536/chat",
        "http://host:-1/chat",
        "http://bad:notport/a",
        "http://[::1]:8080/chat",
        "http://[::1]/chat",
        "http://::1:8080/chat",
        "http://[::1/chat",
        "",
        "://broken",
        "ws://Relay.IO/ws",
    ]:
        rows.append({"op": "relay_key", "url": url})

    # 2. Failure streak, 90s failure window, 404 immediate quarantine, success recovery
    rows.append({"op": "reset", "max_entries": 64})
    u1 = "https://relay-a.example.com/v1/chat"
    rows.append({"op": "is_down", "url": u1, "now": 100.0})
    rows.append({"op": "state", "url": u1, "now": 100.0})
    # First 502: below threshold=2 -> still healthy
    rows.append({"op": "fail", "url": u1, "status": 502, "reason": "bad gateway " + "বাংলা" * 20, "now": 100.0})
    rows.append({"op": "is_down", "url": u1, "now": 100.0})
    rows.append({"op": "state", "url": u1, "now": 105.0})
    # Exactly at 90s window (190.0 - 100.0 == 90.0, NOT > 90.0) -> 2nd consecutive opens cooldown!
    rows.append({"op": "fail", "url": u1, "status": 503, "reason": "service unavailable", "now": 190.0})
    rows.append({"op": "is_down", "url": u1, "now": 190.0})
    rows.append({"op": "is_down", "url": u1, "now": 309.99})
    # UB-116(d): 0 < remaining < 0.05 -> state="down" yet down_remaining_s="0.0"
    rows.append({"op": "state", "url": u1, "now": 309.97})
    rows.append({"op": "is_down", "url": u1, "now": 310.0})
    rows.append({"op": "state", "url": u1, "now": 310.0})
    # Beyond 90s window resets streak back to 1
    rows.append({"op": "fail", "url": u1, "status": 500, "reason": "stale streak reset", "now": 350.0})
    rows.append({"op": "state", "url": u1, "now": 350.0})
    # UB-116(c): purge counts expired down_until > 0!
    rows.append({"op": "purge"})

    # 3. 404 opens immediately + env overrides (cooldown & threshold)
    rows.append({"op": "reset", "max_entries": 64})
    u2 = "https://relay-b.example.com/chat"
    rows.append({"op": "fail", "url": u2, "status": 404, "reason": "route missing", "now": 50.0, "env": {"SUPREMEAI_RELAY_COOLDOWN_S": "30"}})
    rows.append({"op": "is_down", "url": u2, "now": 79.9})
    rows.append({"op": "is_down", "url": u2, "now": 80.0})
    rows.append({"op": "success", "url": u2, "now": 85.0})
    rows.append({"op": "state", "url": u2, "now": 85.0})
    # Invalid env falls back to defaults (120s, threshold 2)
    rows.append({"op": "fail", "url": u2, "status": 502, "reason": "err1", "now": 100.0, "env": {"SUPREMEAI_RELAY_COOLDOWN_S": "-5", "SUPREMEAI_RELAY_FAILURE_THRESHOLD": "0"}})
    rows.append({"op": "fail", "url": u2, "status": 502, "reason": "err2", "now": 101.0, "env": {"SUPREMEAI_RELAY_COOLDOWN_S": "bad", "SUPREMEAI_RELAY_FAILURE_THRESHOLD": "xyz"}})
    rows.append({"op": "state", "url": u2, "now": 150.0})
    # Custom threshold=3
    u3 = "https://relay-c.example.com/chat"
    env_t3 = {"SUPREMEAI_RELAY_FAILURE_THRESHOLD": "3", "SUPREMEAI_RELAY_COOLDOWN_S": "45.5"}
    rows.append({"op": "fail", "url": u3, "status": 504, "reason": "t1", "now": 200.0, "env": env_t3})
    rows.append({"op": "fail", "url": u3, "status": 504, "reason": "t2", "now": 210.0, "env": env_t3})
    rows.append({"op": "is_down", "url": u3, "now": 210.0})
    rows.append({"op": "fail", "url": u3, "status": 504, "reason": "t3", "now": 220.0, "env": env_t3})
    rows.append({"op": "state", "url": u3, "now": 230.0})

    # 4. UB-116(a): IPv6 relay in snapshot() re-parses unbracketed key -> (unparseable-host) / unknown
    rows.append({"op": "fail", "url": "http://[::1]:8080/chat", "status": 404, "reason": "ipv6-404", "now": 240.0})
    rows.append({"op": "state", "url": "http://[::1]:8080/chat", "now": 245.0})
    rows.append({"op": "snapshot", "now": 245.0})
    # Unparseable URL ignored silently on fail/success
    rows.append({"op": "fail", "url": "http://bad:notport/a", "status": 404, "reason": "ignored", "now": 250.0})
    rows.append({"op": "success", "url": "", "now": 250.0})

    # 5. _MAX_ENTRIES eviction (evicts smallest last_seen, first-inserted tie-break)
    rows.append({"op": "reset", "max_entries": 3})
    rows.append({"op": "fail", "url": "https://n1.ex.com/a", "status": 404, "reason": "r1", "now": 10.0})
    rows.append({"op": "fail", "url": "https://n2.ex.com/a", "status": 404, "reason": "r2", "now": 10.0})
    rows.append({"op": "fail", "url": "https://n3.ex.com/a", "status": 404, "reason": "r3", "now": 20.0})
    # n1 and n2 tied at last_seen=10.0 -> n1 (first inserted) evicted when n4 arrives!
    rows.append({"op": "fail", "url": "https://n4.ex.com/a", "status": 404, "reason": "r4", "now": 30.0})
    rows.append({"op": "snapshot", "now": 35.0})
    rows.append({"op": "purge"})
    rows.append({"op": "snapshot", "now": 35.0})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

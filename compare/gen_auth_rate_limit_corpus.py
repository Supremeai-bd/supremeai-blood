#!/usr/bin/env python3
"""Deterministic corpus generator for M22 `auth_rate_limit` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "auth_rate_limit.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. Email bucket hashing & normalization
    for email in [
        "",
        "   ",
        "alice@example.com",
        "  ALICE@Example.COM\t\n",
        "user+tag@sub.domain.co",
        "বাংলা@example.com",
        "Üser@Example.DE",
    ]:
        rows.append({"op": "email_bucket", "email": email})

    # 2. Live env threshold parsing (including UB-115c non-positive clamp to 1)
    for env in [
        {},
        {"LOGIN_RATE_WINDOW_SECONDS": "", "LOGIN_RATE_MAX_PER_IP": "  ", "LOGIN_RATE_MAX_PER_EMAIL": "15"},
        {"LOGIN_RATE_WINDOW_SECONDS": "0", "LOGIN_RATE_MAX_PER_IP": "-5", "LOGIN_RATE_MAX_PER_EMAIL": "+7"},
        {"LOGIN_RATE_WINDOW_SECONDS": "abc", "LOGIN_RATE_MAX_PER_IP": "3.14", "LOGIN_RATE_MAX_PER_EMAIL": "999"},
        {"LOGIN_RATE_WINDOW_SECONDS": " 120 ", "LOGIN_RATE_MAX_PER_IP": " 1 ", "LOGIN_RATE_MAX_PER_EMAIL": " +42 "},
    ]:
        rows.append({"op": "limits", "env": env})

    # 3. Sliding window + UB-115(a) cross-bucket burn + UB-115(b) strict < boundary
    env1 = {"LOGIN_RATE_WINDOW_SECONDS": "10", "LOGIN_RATE_MAX_PER_IP": "2", "LOGIN_RATE_MAX_PER_EMAIL": "3"}
    rows.append({"op": "reset", "cap": 100})
    rows.append({"op": "check", "ip": "1.2.3.4", "email": "victim@ex.com", "now": 100.0, "env": env1})
    rows.append({"op": "check", "ip": "1.2.3.4", "email": "VICTIM@ex.com ", "now": 101.0, "env": env1})
    # IP full (2/2) -> blocked with retry=8.0, yet STILL consumes 3rd email slot (UB-115a)!
    rows.append({"op": "check", "ip": "1.2.3.4", "email": "victim@ex.com", "now": 102.0, "env": env1})
    # Clean IP 9.9.9.9 now ALSO blocked on victim@ex.com!
    rows.append({"op": "check", "ip": "9.9.9.9", "email": "victim@ex.com", "now": 102.5, "env": env1})
    # Retry-after clamping to >= 1.0 when window_s - (now - oldest) < 1.0
    rows.append({"op": "check", "ip": "9.9.9.9", "email": "victim@ex.com", "now": 109.7, "env": env1})
    # Exact boundary now - oldest == window_s (110.0 - 100.0 == 10.0) on fresh IP: NOT evicted (UB-115b)
    rows.append({"op": "check", "ip": "8.8.8.8", "email": "victim@ex.com", "now": 110.0, "env": env1})
    # Strictly past boundary (110.001) on fresh IP: oldest evicted, allowed!
    rows.append({"op": "check", "ip": "7.7.7.7", "email": "victim@ex.com", "now": 110.001, "env": env1})
    # Empty IP defaults to "ip:unknown"
    rows.append({"op": "check", "ip": "", "email": "other@ex.com", "now": 111.0, "env": env1})
    rows.append({"op": "check", "ip": "", "email": "other2@ex.com", "now": 111.5, "env": env1})
    rows.append({"op": "check", "ip": "", "email": "other3@ex.com", "now": 112.0, "env": env1})
    rows.append({"op": "keys"})

    # 4. Both IP and email blocked simultaneously: max(ip_retry, email_retry) returned
    env2 = {"LOGIN_RATE_WINDOW_SECONDS": "20", "LOGIN_RATE_MAX_PER_IP": "1", "LOGIN_RATE_MAX_PER_EMAIL": "1"}
    rows.append({"op": "reset", "cap": 100})
    rows.append({"op": "check", "ip": "10.0.0.1", "email": "a@b.com", "now": 200.0, "env": env2})
    rows.append({"op": "check", "ip": "10.0.0.2", "email": "c@d.com", "now": 205.0, "env": env2})
    # ip 10.0.0.1 oldest=200 (retry 10s), email c@d.com oldest=205 (retry 15s) -> max = 15s
    rows.append({"op": "check", "ip": "10.0.0.1", "email": "c@d.com", "now": 210.0, "env": env2})
    # ip 10.0.0.2 oldest=205 (retry 15s), email a@b.com oldest=200 (retry 10s) -> max = 15s
    rows.append({"op": "check", "ip": "10.0.0.2", "email": "a@b.com", "now": 210.0, "env": env2})

    # 5. _BUCKET_CAP stale-sweep + FIFO insertion-order eviction
    env3 = {"LOGIN_RATE_WINDOW_SECONDS": "10", "LOGIN_RATE_MAX_PER_IP": "5", "LOGIN_RATE_MAX_PER_EMAIL": "5"}
    rows.append({"op": "reset", "cap": 4})
    # Fill 4 buckets (2 IPs + 2 emails) at t=100, t=105
    rows.append({"op": "check", "ip": "1.1.1.1", "email": "u1@ex.com", "now": 100.0, "env": env3})
    rows.append({"op": "check", "ip": "2.2.2.2", "email": "u2@ex.com", "now": 105.0, "env": env3})
    rows.append({"op": "keys"})
    # At t=108, all 4 buckets are still fresh -> FIFO evicts oldest inserted keys!
    rows.append({"op": "check", "ip": "3.3.3.3", "email": "u3@ex.com", "now": 108.0, "env": env3})
    rows.append({"op": "keys"})
    # At t=120, all existing buckets are stale (< 110.0) -> Pass 1 stale-sweep clears them all!
    rows.append({"op": "check", "ip": "4.4.4.4", "email": "u4@ex.com", "now": 120.0, "env": env3})
    rows.append({"op": "keys"})
    # Exact boundary stale sweep: t=130.0 with bucket last_hit=120.0 -> 120.0 < 120.0 is False -> kept, FIFO evicts oldest!
    rows.append({"op": "check", "ip": "5.5.5.5", "email": "u5@ex.com", "now": 125.0, "env": env3})
    rows.append({"op": "check", "ip": "6.6.6.6", "email": "u6@ex.com", "now": 130.0, "env": env3})
    rows.append({"op": "keys"})

    # 6. Default limits (20/20 over 60s) smoke
    rows.append({"op": "reset", "cap": 10000})
    for k in range(22):
        rows.append({"op": "check", "ip": "192.0.2.1", "email": "smoke@ex.com", "now": 1000.0 + k * 0.5})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

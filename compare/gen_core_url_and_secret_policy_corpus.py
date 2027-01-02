#!/usr/bin/env python3
"""Generate deterministic parity corpus for C1a core_url_and_secret_policy."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "core_url_and_secret_policy.txt"

ops: list[dict] = []

# 1. ip_is_blocked: IPv4 CIDRs, IPv6 CIDRs, all 5 embedded IPv4 unwraps, malformed
for ip in [
    "8.8.8.8", "1.1.1.1", "0.0.0.0", "10.1.2.3", "100.64.0.1", "100.127.255.255", "100.128.0.1",
    "127.0.0.1", "169.254.169.254", "172.16.0.1", "172.31.255.255", "172.32.0.1",
    "192.0.0.9", "192.0.2.1", "192.88.99.1", "192.168.1.1", "198.18.0.1", "198.51.100.1",
    "203.0.113.5", "224.0.0.1", "255.255.255.255",
    "::", "::1", "100::1", "64:ff9b:1::1", "2001:db8::1", "3fff::1", "3fff:0fff::1", "3fff:1000::1",
    "fc00::1", "fd12::1", "fe80::1", "ff02::1", "2606:4700:4700::1111",
    "::ffff:10.0.0.1", "::ffff:8.8.8.8",
    "::10.0.0.1", "::8.8.8.8",
    "2002:0a00:0001::1", "2002:0808:0808::1",
    "2001:0000:0808:0808:0000:0000:f5ff:fffe",  # Teredo: public server 8.8.8.8, private client 10.0.0.1 -> blocked!
    "2001:0000:0808:0808:0000:0000:f7f7:f7f7",  # Teredo: public server 8.8.8.8, public client 8.8.8.8 -> allowed!
    "64:ff9b::a9fe:a9fe", "64:ff9b::8.8.8.8",
    "not-an-ip", "01.2.3.4", "",
]:
    ops.append({"op": "ip_blocked", "ip": ip})

# 2. host_literal_is_blocked & normalize_host
for h in [
    "", "  LOCALHOST. ", "[::1]", "metadata.google.internal", "svc.internal", "app.internal.cloudapp.net",
    "fcbayern.com", "fc00::1", "fe80::1", "10.example.com", "172.16.site.org", "172.17.site.org",
    "172.17.0.1", "8.8.8.8", "example.com.", "[2606:4700:4700::1111]",
]:
    ops.append({"op": "host_blocked", "host": h})

# 3. scheme_is_allowed & parse_url
for s in ["http", "HTTPS", " file ", "javascript", "ftp", ""]:
    ops.append({"op": "scheme_allowed", "scheme": s})
for u in [
    "https://Example.COM:8443/path?x=1",
    "http://user:pass@example.com/a",
    "http://@example.com/a",
    "https://[2606:4700:4700::1111]:443/x",
    "ftp://example.com/file",
    "http:///missing-host",
    "https://example.com:99999/badport",
]:
    ops.append({"op": "parse_url", "url": u})

# 4. secret_policy
ops.append({"op": "jwt_secret", "canonical": "  short  ", "legacy": "x" * 64, "supabase": "y" * 64})
ops.append({"op": "jwt_secret", "canonical": "   ", "legacy": "legacy_val ", "supabase": "y" * 64})
ops.append({"op": "jwt_secret", "canonical": "", "legacy": "", "supabase": " " + "z" * 64 + " "})
ops.append({"op": "jwt_secret", "canonical": "", "legacy": "", "supabase": "z" * 63})

# 5. web_learning_policy
ops.append({"op": "web_learning", "host": "docs.python.org"})
ops.append({"op": "web_learning", "host": "localhost"})
ops.append({"op": "web_learning", "host": "localhost."})  # UB: trailing dot bypasses blocklist!
ops.append({"op": "web_learning", "host": "unknown.org"})
ops.append({"op": "web_learning", "env_strict": "false", "host": "unknown.org"})
ops.append({"op": "web_learning", "env_allow": "*.example.com", "env_block": "bad.example.com", "host": "sub.example.com"})
ops.append({"op": "web_learning", "env_allow": "*.example.com", "env_block": "bad.example.com", "host": "example.com"})
ops.append({"op": "web_learning", "env_allow": "*.example.com", "env_block": "bad.example.com", "host": "bad.example.com"})
ops.append({"op": "web_learning", "env_allow": "   ", "host": "docs.python.org"})  # UB: whitespace wipes default allow!

# 6. enum_guard
ops.append({"op": "enum_guard", "value": " low ", "context": "Policy"})
ops.append({"op": "enum_guard", "value": "high_risk", "context": "Policy"})
ops.append({"op": "enum_guard", "value": "bad", "context": "Policy"})
ops.append({"op": "enum_guard", "is_str": False, "value": "42", "context": "Policy", "fallback": True})

# 7. error fingerprint
ops.append({"op": "fingerprint", "msg": "Conn 10.0.0.1:5432 id 550e8400-e29b-41d4-a716-446655440000 at 0xdeadbeef took 3.14s"})
ops.append({"op": "fingerprint", "msg": "Version 999.999.999.999 failed after 12 retries", "exc_type": "RuntimeError", "module": "app.py", "func": "run"})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

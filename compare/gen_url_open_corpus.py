#!/usr/bin/env python3
"""Deterministic corpus generator for M34 `url_open` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "url_open.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. _looks_internal (restricted names/suffixes, IPv4/IPv6 special-purpose, hex/decimal/octal literals, public)
    for host in [
        "localhost",
        "LOCALHOST.",
        "0.0.0.0",
        "metadata",
        "metadata.google.internal",
        "db.internal",
        "dev.localhost",
        "mybox.local",
        "8.8.8.8",
        "1.1.1.1",
        "10.0.0.1",
        "100.64.0.1",
        "100.128.0.1",
        "127.0.0.1",
        "169.254.169.254",
        "172.16.0.1",
        "172.32.0.1",
        "192.0.0.1",
        "192.0.0.9",
        "192.0.2.1",
        "192.168.1.1",
        "198.18.0.1",
        "224.0.0.1",
        "240.0.0.1",
        "::1",
        "::",
        "::ffff:127.0.0.1",
        "::ffff:8.8.8.8",
        "fc00::1",
        "fe80::1%eth0",
        "ff02::1",
        "2001:db8::1",
        "2002::1",
        "2606:4700:4700::1111",
        "64:ff9b::8.8.8.8",
        "0x7f.0.0.1",
        "0177.0.0.1",
        "2130706433",
        "0x7f000001",
        "example.com",
        "docs.supremeai.studio",
    ]:
        rows.append({"op": "looks_internal", "host": host})

    # 2. extract_url (public, trailing punctuation, UB-151a/b/c, latest user turn, multimodal list, empty)
    for msgs in [
        [],
        [{"role": "assistant", "content": "https://example.com"}],
        [{"role": "user", "content": "no links here"}],
        [{"role": "user", "content": "Check https://example.com/path?a=1&b=2."}],
        [{"role": "user", "content": "HTTPS://DOCS.PYTHON.ORG/3/library/index.html;"}],
        # Word boundary prevents matching foohttps://...
        [{"role": "user", "content": "foohttps://example.com"}],
        # Earlier user msg has URL, latest user msg does not -> None!
        [{"role": "user", "content": "https://example.com"}, {"role": "user", "content": "thanks"}],
        # Latest user msg has list content -> None
        [{"role": "user", "content": [{"type": "text", "text": "https://example.com"}]}],
        # UB-151(a): internal first URL blocks later public URL
        [{"role": "user", "content": "Compare http://127.0.0.1 and https://example.com"}],
        # UB-151(b): strips balanced trailing ')'
        [{"role": "user", "content": "Read https://en.wikipedia.org/wiki/Python_(programming_language)"}],
        # UB-151(c): _URL_RE stops at ']', crashing even valid bracketed IPv6 URLs with ValueError!
        [{"role": "user", "content": "open https://[2606:4700:4700::1111]/status"}],
        [{"role": "user", "content": "open https://[::1/bad"}],
    ]:
        rows.append({"op": "extract_url", "messages": msgs})

    # 3. format_url_content (normal, truncation, >8 links + falsy links, missing body)
    rows.append(
        {
            "op": "format_content",
            "result": {
                "title": "A" * 170,
                "url": "https://example.com",
                "content": "  hello world  ",
                "links": [f"https://ex.com/{i}" for i in range(10)],
            },
        }
    )
    rows.append(
        {
            "op": "format_content",
            "result": {
                "title": "Empty",
                "url": "https://example.com/empty",
                "content": "   ",
                "links": ["", None, "https://ok.example/a"],
            },
        }
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

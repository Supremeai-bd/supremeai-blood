"""Deterministic corpus generator for `stealth_webhook` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "stealth_webhook.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. normalize_target (including UB-079 /api/chat -> /api/v1/chat/completions)
    urls = [
        "https://relay.example.com",
        "https://relay.example.com/",
        "https://relay.example.com///",
        "https://relay.example.com/v1",
        "https://relay.example.com/v1/",
        "https://relay.example.com/v1/chat/completions",
        "https://relay.example.com/v1/chat/completions/",
        "https://relay.example.com/chat",
        "https://relay.example.com/chat/",
        "https://relay.example.com/dispatch",
        "https://relay.example.com/mcp",
        "https://relay.example.com/api/chat",
        "https://relay.example.com/api/chat/",
        "https://relay.example.com/foo/bar/api/chat?token=1&mode=fast",
        "https://relay.example.com/v1/chat/completions?foo=bar",
        "https://relay.example.com/v1?x=1",
        "http://localhost:8080",
        "http://127.0.0.1:9000/chat?a=b",
        "relay.internal:3000",
        "relay.internal:3000/api/chat",
        "relay.internal/mcp?z=9",
        "https://relay.example.com/mychat",
        "https://relay.example.com/v1/chat",
        "https://relay.example.com/api/v1/chat",
        "httpsx://relay.example.com/chat",
    ]
    for u in urls:
        ops.append({"op": "normalize_target", "url": u})

    # 2. assemble_sse_completion (valid, multi-chunk, CRLF, UB-081 meta/content quirks, malformed JSON, empty)
    sse_cases = [
        "",
        "plain text without prefix",
        "event: message\ndata: [DONE]\n",
        "data: not-json\ndata: [DONE]\n",
        "data: []\ndata: 123\ndata: \"str\"\ndata: null\n",
        "data: {\"choices\":[]}\n",
        "data: {\"choices\":[{\"delta\":{}}]}\n",
        "data: {\"choices\":[{\"delta\":{\"content\":\"\"}}]}\n",
        "data: {\"choices\":[{\"delta\":{\"content\":null}}]}\n",
        "data: {\"choices\":[{\"delta\":{\"content\":false}}]}\n",
        "data: {\"choices\":[{\"delta\":{\"content\":0}}]}\n",
        "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}\n",
        "data: {\"id\":\"c1\",\"created\":1700000000,\"model\":\"gpt-fast\",\"choices\":[{\"delta\":{\"content\":\"Hello \"}}]}\n"
        "data: {\"id\":\"c2\",\"created\":999,\"model\":\"other\",\"choices\":[{\"delta\":{\"content\":\"world!\"}}]}\n"
        "data: [DONE]\n",
        # CRLF + spaces around data: + comment lines
        ": keepalive\r\n  data:   {\"id\":\"crlf-1\",\"choices\":[{\"delta\":{\"content\":\"A\"}}]}  \r\n\r\n"
        "data:{\"choices\":[{\"delta\":{\"content\":\"B\"}}]}\r\ndata: [DONE]\r\n",
        # UB-081: empty {} is falsy so next non-empty dict becomes meta!
        "data: {}\ndata: {\"id\":\"meta-2\",\"model\":\"m2\",\"created\":42,\"supremeai\":{\"route\":\"stealth\"},\"choices\":[{\"delta\":{\"content\":\"ok\"}}]}\n",
        # UB-081: non-string truthy content (123, true) stringified; falsy (0, false, "") skipped
        "data: {\"choices\":[{\"delta\":{\"content\":123}}]}\n"
        "data: {\"choices\":[{\"delta\":{\"content\":true}}]}\n"
        "data: {\"choices\":[{\"delta\":{\"content\":0}}]}\n"
        "data: {\"choices\":[{\"delta\":{\"content\":false}}]}\n"
        "data: {\"choices\":[{\"delta\":{\"content\":\"-end\"}}]}\n",
        # Fallback from falsy delta to message.content
        "data: {\"choices\":[{\"delta\":null,\"message\":{\"content\":\"from-msg\"}}]}\n",
        "data: {\"choices\":[{\"delta\":{},\"message\":{\"content\":\"from-empty-delta\"}}]}\n",
        # Multiple choices in one SSE event
        "data: {\"choices\":[{\"delta\":{\"content\":\"c0-\"}},{\"delta\":{\"content\":\"c1\"}}]}\n",
        # Explicit null id/created/model/supremeai in meta (meta.get preserves null when key present!)
        "data: {\"id\":null,\"created\":null,\"model\":null,\"supremeai\":null,\"choices\":[{\"delta\":{\"content\":\"n\"}}]}\n",
        # Valid JSON chunk mixed with broken JSON chunk
        "data: {broken\ndata: {\"id\":\"mix\",\"choices\":[{\"delta\":{\"content\":\"good\"}}]}\ndata: {also-broken\n",
        # Unicode Bengali content
        "data: {\"id\":\"bn-1\",\"choices\":[{\"delta\":{\"content\":\"হ্যালো \"}}]}\ndata: {\"choices\":[{\"delta\":{\"content\":\"বিশ্ব\"}}]}\n",
        # Multiple dict choices with mixed empty/valid delta
        "data: {\"choices\":[{\"delta\":{}},{\"delta\":{\"content\":\"ok\"}}]}\n",
    ]
    for s in sse_cases:
        ops.append({"op": "assemble_sse_completion", "text": s})

    # 3. parse_relay_response_body (JSON vs SSE fallback vs invalid vs empty)
    bodies = [
        "",
        "{\"id\":\"j1\",\"choices\":[{\"message\":{\"content\":\"hi\"}}]}",
        "[1,2,3]",
        "\"just-a-string\"",
        "42",
        "true",
        "not json and not sse",
        "data: {\"id\":\"sse-fb\",\"choices\":[{\"delta\":{\"content\":\"streamed\"}}]}\ndata: [DONE]\n",
        "data: {broken}\n",
        "<html>502 Bad Gateway</html>",
    ]
    for b in bodies:
        ops.append({"op": "parse_relay_response_body", "body": b})

    # 4. parse_stdlib_endpoint (http, https, explicit port, bare host, httpsx UB-081, IPv6 UB-081, empty, bad port)
    ep_urls = [
        "",
        "https://relay.example.com",
        "http://relay.example.com",
        "https://relay.example.com:8443/api/chat?a=1",
        "http://localhost:8080/chat",
        "relay.local:9090/v1",
        "relay.local",
        "httpsx://relay.example.com/chat",
        "http://[::1]:8080/chat",
        "http://relay.example.com:notaport/chat",
        "https://relay.example.com/v1/chat/completions",
    ]
    for u in ep_urls:
        ops.append({"op": "parse_stdlib_endpoint", "url": u})

    # 5. build_stdlib_http_request & build_pooled_headers (UB-080 contrast)
    for sec in [None, "", "s3cr3t-key", "tok with spaces"]:
        ops.append({"op": "build_pooled_headers", "secret": sec})
        for u in ["", "https://relay.example.com/api/chat", "http://127.0.0.1:8080/chat", "http://[::1]:8080/chat"]:
            ops.append({
                "op": "build_stdlib_http_request",
                "url": u,
                "secret": sec,
                "body": "{\"model\":\"supremeai-fast\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}]}",
            })

    # 6. parse_stdlib_http_response
    resp_cases = [
        ("HTTP/1.1 200 OK\r\n", ["Content-Type: application/json\r\n", "Content-Length: 11\r\n", "\r\n"], "{\"ok\":true}"),
        ("HTTP/1.1 200 OK\r\n", ["content-length: 0\r\n", "\r\n"], ""),
        ("HTTP/1.1 502 Bad Gateway\r\n", ["Content-Type: text/html\r\n", "\r\n"], "<html>502</html>"),
        ("HTTP/1.1 200 OK\r\n", ["Content-Type: text/event-stream\r\n", "\r\n"], "data: {\"choices\":[{\"delta\":{\"content\":\"ok\"}}]}\n"),
        ("HTTP/1.1 404 Not Found\r\n", ["X-Custom: a:b:c\r\n", "Content-Length: bad\r\n", "\r\n"], "{\"error\":\"not_found\"}"),
        ("GARBAGE\r\n", ["\r\n"], "{}"),
        ("HTTP/1.1 notnum OK\r\n", ["\r\n"], "{}"),
        ("", [], ""),
        ("HTTP/1.0 201 Created\n", ["Content-Length: 5\n", "\n"], "[1,2]"),
        ("HTTP/1.1 200 OK\r\n", ["NoColonHeader\r\n", "Content-Length: 4\r\n", "\r\n"], "true"),
    ]
    for sl, hl, bd in resp_cases:
        ops.append({"op": "parse_stdlib_http_response", "status_line": sl, "header_lines": hl, "body": bd})

    # 7. decide_pooled_outcome full matrix
    for u in ["", "https://relay.example.com/api/chat"]:
        for down in [False, True]:
            for ok in [False, True]:
                for st in [200, 201, 299, 302, 404, 500, 503]:
                    for bd in ["", "{\"id\":\"1\"}", "data: {\"choices\":[{\"delta\":{\"content\":\"x\"}}]}\n", "err"]:
                        if u == "" and (down or not ok or st != 200 or bd != ""):
                            continue
                        if down and (not ok or st != 200 or bd != ""):
                            continue
                        if not ok and (st != 200 or bd != ""):
                            continue
                        ops.append({
                            "op": "decide_pooled_outcome",
                            "url": u,
                            "relay_down": down,
                            "transport_ok": ok,
                            "status": st,
                            "body": bd,
                        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

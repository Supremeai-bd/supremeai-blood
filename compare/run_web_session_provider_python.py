#!/usr/bin/env python3
"""Reference Python runner for M52 web_session_provider parity suite."""
from __future__ import annotations

import asyncio
import base64
import gzip
import importlib.util
import json
import logging
import os
import sys
import types
from pathlib import Path

logging.disable(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "reference" / "python" / "gateway_pkg" / "service" / "providers" / "web_session.py"


class _FakeTimeout(Exception):
    pass


class _FakeResp:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text

    def json(self):
        return json.loads(self.text)


def _round_milli(f: float) -> int:
    return int(f * 1000.0 + 0.5) if f >= 0.0 else int(f * 1000.0 - 0.5)


def _load_mod(clock_box, relay_state):
    httpx_stub = types.ModuleType("httpx")
    httpx_stub.TimeoutException = _FakeTimeout

    class _FakeAsyncClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            out = relay_state["outcome"]
            if out == "timeout":
                raise _FakeTimeout("timed out")
            if out == "error":
                raise RuntimeError("boom")
            return _FakeResp(relay_state["status"], relay_state["body"])

    httpx_stub.AsyncClient = _FakeAsyncClient
    sys.modules["httpx"] = httpx_stub

    # Clear env before module import so module-level singleton is clean
    for k in (
        "AI_FLEET_COOKIES_GZIP_B64", "AI_SESSION_FLEET_COOKIES",
        "GEMINI_SESSION_COOKIE", "GEMINI_TOKEN", "GEMINI_WEB_TOKEN",
        "CHATGPT_SESSION_TOKEN", "CHATGPT_COOKIE", "CHATGPT_WEB_TOKEN",
        "CLAUDE_SESSION_KEY", "CLAUDE_COOKIE", "CLAUDE_WEB_KEY",
    ):
        os.environ.pop(k, None)

    spec = importlib.util.spec_from_file_location("gateway.service.providers.web_session", str(SRC))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gateway.service.providers.web_session"] = mod
    spec.loader.exec_module(mod)

    class _FakeTime:
        @staticmethod
        def time():
            return clock_box[0]

    mod.time = _FakeTime
    return mod


def main() -> int:
    clock = [1000.0]
    relay_state = {"outcome": "ok", "status": 200, "body": ""}
    mod = _load_mod(clock, relay_state)
    bridge = mod.WebSessionBridge()
    bridge.accounts = []

    ENV_KEYS = (
        "AI_FLEET_COOKIES_GZIP_B64", "AI_SESSION_FLEET_COOKIES",
        "GEMINI_SESSION_COOKIE", "GEMINI_TOKEN", "GEMINI_WEB_TOKEN",
        "CHATGPT_SESSION_TOKEN", "CHATGPT_COOKIE", "CHATGPT_WEB_TOKEN",
        "CLAUDE_SESSION_KEY", "CLAUDE_COOKIE", "CLAUDE_WEB_KEY",
    )

    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]
        if op == "new":
            bridge.accounts = []
            out.append(json.dumps({"ok": True}, separators=(",", ":"), sort_keys=True))
        elif op == "load":
            bridge.accounts = []
            for k in ENV_KEYS:
                os.environ.pop(k, None)
            if req.get("fleet_ok"):
                raw_json = json.dumps(req.get("cookies", [])).encode("utf-8")
                os.environ["AI_FLEET_COOKIES_GZIP_B64"] = base64.b64encode(gzip.compress(raw_json)).decode("ascii")
            for k, v in (req.get("env") or {}).items():
                os.environ[k] = v
            bridge._load_accounts_from_env()
            for k in ENV_KEYS:
                os.environ.pop(k, None)
            accs = [
                {
                    "ewma_milli": _round_milli(a.ewma_latency_ms),
                    "label": a.label,
                    "provider": a.provider,
                    "rate_cap": a.rate_limit_cap,
                    "rate_window": _round_milli(a.rate_limit_window),
                    "token": a.token,
                }
                for a in bridge.accounts
            ]
            out.append(json.dumps({"accounts": accs}, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        elif op == "add":
            bridge.accounts.append(mod.WebSessionAccount(
                provider=req.get("provider", "gemini"),
                token=req.get("token", "tok"),
                label=req.get("label", ""),
            ))
            out.append(json.dumps({"count": len(bridge.accounts)}, separators=(",", ":"), sort_keys=True))
        elif op == "success":
            clock[0] = float(req.get("now", 1000.0))
            a = bridge.accounts[int(req.get("idx", 0))]
            a.mark_success(latency_ms=float(req.get("latency_ms", 0.0)))
            out.append(json.dumps(
                {"ewma_milli": _round_milli(a.ewma_latency_ms), "health": a.health_score, "total": a.total_requests},
                separators=(",", ":"), sort_keys=True,
            ))
        elif op == "injury":
            clock[0] = float(req.get("now", 1000.0))
            a = bridge.accounts[int(req.get("idx", 0))]
            a.mark_injury(
                status_code=int(req.get("status_code", 429)),
                cooldown_seconds=float(req.get("cooldown_seconds", 60.0)),
                latency_ms=float(req.get("latency_ms", 0.0)),
            )
            out.append(json.dumps(
                {
                    "cooldown_milli": _round_milli(a.cooldown_until),
                    "ewma_milli": _round_milli(a.ewma_latency_ms),
                    "failed": a.failed_requests,
                    "health": a.health_score,
                },
                separators=(",", ":"), sort_keys=True,
            ))
        elif op == "captcha":
            clock[0] = float(req.get("now", 1000.0))
            a = bridge.accounts[int(req.get("idx", 0))]
            a.mark_captcha()
            out.append(json.dumps(
                {"cooldown_milli": _round_milli(a.cooldown_until), "health": a.health_score, "is_captcha": a.is_captcha},
                separators=(",", ":"), sort_keys=True,
            ))
        elif op == "rate_limited":
            clock[0] = float(req.get("now", 1000.0))
            a = bridge.accounts[int(req.get("idx", 0))]
            a.mark_rate_limited()
            out.append(json.dumps(
                {"cooldown_milli": _round_milli(a.cooldown_until), "health": a.health_score},
                separators=(",", ":"), sort_keys=True,
            ))
        elif op == "candidate":
            clock[0] = float(req.get("now", 1000.0))
            prov = req.get("provider") or None
            c = bridge.get_candidate(provider=prov)
            out.append(json.dumps(
                {"label": c.label if c else None, "provider": c.provider if c else None},
                separators=(",", ":"), sort_keys=True, ensure_ascii=False,
            ))
        elif op == "status":
            clock[0] = float(req.get("now", 1000.0))
            st = bridge.status()
            out.append(json.dumps(
                {
                    "accounts": [
                        {
                            "available": a["available"],
                            "cooldown_milli": _round_milli(a["cooldown_until"]),
                            "failed_requests": a["failed_requests"],
                            "health_score": a["health_score"],
                            "is_captcha": a["is_captcha"],
                            "label": a["label"],
                            "provider": a["provider"],
                            "total_requests": a["total_requests"],
                        }
                        for a in st["accounts"]
                    ],
                    "healthy_accounts": st["healthy_accounts"],
                    "total_accounts": st["total_accounts"],
                },
                separators=(",", ":"), sort_keys=True, ensure_ascii=False,
            ))
        elif op == "is_captcha":
            res = bridge._is_captcha_response(int(req.get("status_code", 200)), req.get("body", ""))
            out.append(json.dumps({"captcha": res}, separators=(",", ":"), sort_keys=True))
        elif op == "headers":
            h = bridge._build_headers(req.get("service", ""))
            out.append(json.dumps(
                {"origin": h.get("Origin"), "referer": h.get("Referer")},
                separators=(",", ":"), sort_keys=True,
            ))
        elif op == "forward":
            clock[0] = float(req.get("now", 1000.0))
            has_wh = bool(req.get("has_webhook", False))
            relay_state["outcome"] = req.get("relay_outcome", "ok")
            relay_state["status"] = int(req.get("relay_status", 200))
            relay_state["body"] = req.get("relay_body", "")
            captcha_ft = False
            if has_wh and relay_state["outcome"] == "ok":
                captcha_ft = bridge._is_captcha_response(relay_state["status"], relay_state["body"])
            st, data = asyncio.run(bridge.forward_web_chat(
                payload=req.get("payload", {}),
                webhook_url="https://relay.example/chat" if has_wh else None,
            ))
            kind = "relay_passthrough"
            wrapped_reply = False
            wrapped_model = ""
            reply_content = ""
            error = ""
            provider = ""
            account_label = ""
            if has_wh and relay_state["outcome"] == "timeout":
                kind = "relay_timeout"
                error = data.get("error", "")
            elif has_wh and relay_state["outcome"] == "error":
                kind = "relay_error"
                error = data.get("error", "")
            elif has_wh and not captcha_ft:
                if isinstance(data, dict) and str(data.get("id", "")).startswith("chatcmpl-web-"):
                    kind = "relay_wrapped"
                    wrapped_reply = True
                    wrapped_model = str(data.get("model", ""))
                    reply_content = str(data["choices"][0]["message"]["content"])
                else:
                    kind = "relay_passthrough"
            else:
                if st == 400:
                    kind = "no_prompt"
                    error = data.get("error", "")
                elif st == 503 and "provider" in data:
                    kind = "native_unimplemented"
                    error = data.get("error", "")
                    provider = data.get("provider", "")
                    account_label = data.get("account", "")
                else:
                    kind = "no_accounts"
                    error = data.get("error", "")
            out.append(json.dumps(
                {
                    "account_label": account_label,
                    "captcha_fallthrough": captcha_ft,
                    "error": error,
                    "kind": kind,
                    "provider": provider,
                    "reply_content": reply_content,
                    "status": st,
                    "wrapped_model": wrapped_model,
                    "wrapped_reply": wrapped_reply,
                },
                separators=(",", ":"), sort_keys=True, ensure_ascii=False,
            ))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Reference side of the provider_chain parity harness (upstream module, unchanged).

Script lines: see provider_chain_harness.blood.
"""
import asyncio
import json
import math
import os
import sys
import types

# Stub httpx before importing upstream provider_chain (only httpx.HTTPError is needed offline).
_httpx_stub = types.ModuleType("httpx")


class _HTTPError(Exception):
    pass


_httpx_stub.HTTPError = _HTTPError
sys.modules["httpx"] = _httpx_stub

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

import circuit_breaker as cb_mod  # noqa: E402
from gateway_pkg import provider_chain as pc  # noqa: E402
from gateway_pkg.config import Endpoint  # noqa: E402


def split_first_eq(raw: str) -> tuple[str, str]:
    idx = raw.find("=")
    if idx < 0:
        return (raw, "")
    return (raw[:idx], raw[idx + 1 :])


def parse_env(f: list[str], start: int) -> dict[str, str]:
    env: dict[str, str] = {}
    for raw in f[start:]:
        k, v = split_first_eq(raw)
        env[k] = v
    return env


def fmt_opt_str(opt: str | None) -> str:
    if opt is None:
        return "NONE"
    return "EMPTY" if opt == "" else opt


def fmt_f64_opt(opt: float | None) -> str:
    if opt is None:
        return "none"
    if math.isnan(opt):
        return "nan"
    if math.isinf(opt):
        return "inf" if opt > 0 else "-inf"
    return f"{opt:.6f}"


def parse_chain(spec: str) -> tuple[Endpoint, ...]:
    if spec == "-" or not spec:
        return ()
    out: list[Endpoint] = []
    for item in spec.split(","):
        pm = item.split(":")
        prov = pm[0] if len(pm) > 0 else ""
        model = pm[1] if len(pm) > 1 else ""
        out.append(Endpoint(provider=prov, model=model))
    return tuple(out)


def fmt_ledger(entries: list[dict]) -> str:
    parts: list[str] = []
    for e in entries:
        st = str(e["status"]) if "status" in e else "-"
        lat = str(e["latency_ms"]) if "latency_ms" in e else "-"
        det = str(e["detail"]) if "detail" in e else "-"
        parts.append(f"{e['index']}:{e['provider']}:{e['model']}:{e['outcome']}:{st}:{lat}:{det}")
    return "[" + ";".join(parts) + "]"


class _FakeResponse:
    def __init__(self, status: int, body: bytes):
        self.status_code = status
        self.headers: dict[str, str] = {}
        self.content = body


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    clock_box = [0.0]
    cb_mod.time.monotonic = lambda: clock_box[0]
    cb = cb_mod.CircuitBreaker(failure_threshold=3, cooldown_s=60, half_open_max=1)

    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        if op == "url":
            out.append(pc._completions_url(f[1]))
        elif op == "failover":
            out.append("1" if int(f[1]) in pc.FAILOVER_STATUS else "0")
        elif op == "secret":
            out.append("1" if pc.is_valid_secret(f[1]) else "0")
        elif op == "shared":
            out.append("1" if pc.is_shared_pool_key_env(f[1]) else "0")
        elif op == "retry_after":
            headers: dict[str, str] = {}
            for raw in f[1:]:
                k, v = split_first_eq(raw)
                headers[k] = v
            r = pc.AttemptResult(Endpoint("p", "m"), 429, headers, b"", 0)
            out.append(fmt_f64_opt(r.retry_after_s))
        elif op == "body":
            pairs = []
            for raw in f[1:]:
                k, v = split_first_eq(raw)
                pairs.append(f"{json.dumps(k)}:{v}")
            payload = ("{" + ",".join(pairs) + "}").encode("utf-8")
            res = pc._forwarded_body(payload)
            out.append(
                ";".join(
                    f"{k}={json.dumps(v, separators=(',', ':'))}" for k, v in res.items()
                )
            )
        elif op == "resolve":
            env = parse_env(f, 2)
            saved = dict(os.environ)
            try:
                os.environ.clear()
                os.environ.update(env)
                b, k = pc._resolve_provider_base_key(f[1])
            finally:
                os.environ.clear()
                os.environ.update(saved)
            out.append(f"base={fmt_opt_str(b)} key={fmt_opt_str(k)}")
        elif op == "collect":
            ak = None if f[2] == "NONE" else ("" if f[2] == "EMPTY" else f[2])
            env = parse_env(f, 3)
            saved = dict(os.environ)
            try:
                os.environ.clear()
                os.environ.update(env)
                keys = pc._collect_provider_keys(f[1], ak)
            finally:
                os.environ.clear()
                os.environ.update(saved)
            out.append(",".join(keys) if keys else "-")
        elif op == "cb_init":
            cb = cb_mod.CircuitBreaker(
                failure_threshold=int(f[1]),
                cooldown_s=int(f[2]),
                half_open_max=int(f[3]),
            )
            out.append("ok")
        elif op == "cb_fail":
            clock_box[0] = float(int(f[1]))
            cb.record_failure(f[2])
            out.append(cb.state_of(f[2]).value)
        elif op == "cb_ok":
            cb.record_success(f[1])
            out.append(cb.state_of(f[1]).value)
        elif op == "cb_state":
            out.append(cb.state_of(f[1]).value)
        elif op == "exec":
            clock_box[0] = float(int(f[1]))
            use_cb = f[2] == "1"
            chain = parse_chain(f[3])
            specs = [] if (len(f) <= 4 or f[4] == "-" or not f[4]) else f[4].split(";")
            calls: list[str] = []
            idx_box = [0]

            async def attempt(ep: Endpoint, _payload: bytes):
                calls.append(f"{ep.provider}:{ep.model}")
                cur = idx_box[0]
                idx_box[0] += 1
                if cur >= len(specs):
                    raise RuntimeError("no_more_outcomes")
                raw = specs[cur]
                if raw.startswith("err:"):
                    raise RuntimeError(raw[4:])
                p = raw.split(":")
                status = int(p[1]) if len(p) > 1 else 200
                lat = int(p[2]) if len(p) > 2 else 0
                body = (p[3] if len(p) > 3 else "").encode("utf-8")
                return pc.AttemptResult(ep, status, {}, body, lat)

            try:
                res = asyncio.run(
                    pc.execute_chain(
                        chain,
                        b"{}",
                        attempt_fn=attempt,
                        circuit_breaker=(cb if use_cb else None),
                    )
                )
                calls_s = ",".join(calls)
                out.append(
                    f"OK {res.endpoint.provider}:{res.endpoint.model} {res.status} {res.latency_ms} {res.body.decode('utf-8')} calls=[{calls_s}]"
                )
            except pc.ProviderChainExhausted as exc:
                calls_s = ",".join(calls)
                out.append(
                    f"EXHAUSTED {exc} ledger={fmt_ledger(exc.ledger)} calls=[{calls_s}]"
                )
        elif op == "rotate":
            ep = Endpoint(provider=f[1], model=f[2])
            specs = [] if (f[3] == "-" or not f[3]) else f[3].split(";")
            env = parse_env(f, 4)
            tried: list[str] = []
            idx_box = [0]

            class _FakeClient:
                async def post(self, url, json=None, headers=None, timeout=None):
                    auth = (headers or {}).get("Authorization", "")
                    key = auth[7:] if auth.startswith("Bearer ") else auth
                    tried.append(f"{url}|{key}")
                    cur = idx_box[0]
                    idx_box[0] += 1
                    if cur >= len(specs):
                        raise _HTTPError("no_more_outcomes")
                    raw = specs[cur]
                    if raw.startswith("err:"):
                        raise _HTTPError(raw[4:])
                    p = raw.split(":")
                    status = int(p[1]) if len(p) > 1 else 200
                    body = (p[3] if len(p) > 3 else "").encode("utf-8")
                    return _FakeResponse(status, body)

            saved_env = dict(os.environ)
            saved_client = pc._http_client
            try:
                os.environ.clear()
                os.environ.update(env)
                pc._http_client = lambda: _FakeClient()
                res = asyncio.run(pc._default_attempt(ep, b"{}"))
                tried_s = ",".join(tried)
                out.append(
                    f"OK {res.status} {res.body.decode('utf-8')} tried=[{tried_s}]"
                )
            except RuntimeError as exc:
                tried_s = ",".join(tried)
                out.append(f"ERR {exc} tried=[{tried_s}]")
            finally:
                pc._http_client = saved_client
                os.environ.clear()
                os.environ.update(saved_env)
        else:
            out.append("err")

    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run a gateway_config parity script against vendored apps/gateway/config.py."""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference" / "python"))

from gateway_pkg import config as cfg
from gateway_pkg.service import adaptive_routing


def split_first_eq(s: str) -> tuple[str, str]:
    idx = s.find("=")
    if idx < 0:
        return s, ""
    return s[:idx], s[idx + 1 :]


def parse_env(fields: list[str], start: int) -> dict[str, str]:
    env: dict[str, str] = {}
    for raw in fields[start:]:
        if raw and raw != "-":
            k, v = split_first_eq(raw)
            env[k] = v
    return env


def join_or_dash(xs: list[str], sep: str) -> str:
    return "-" if not xs else sep.join(xs)


def fmt_opt_int(v: int | None) -> str:
    return "-" if v is None else str(v)


def fmt_opt_str(v: str | None) -> str:
    return "-" if v is None else v


def fmt_endpoints(eps: tuple[cfg.Endpoint, ...]) -> str:
    return join_or_dash([f"{ep.provider}/{ep.model}" for ep in eps], ",")


def fmt_config(c: cfg.GatewayConfig) -> str:
    chain_parts = [f"{name}:{fmt_endpoints(eps)}" for name, eps in c.chains.items()]
    key_parts = []
    for key_id, rec in c.api_keys.items():
        sc_s = join_or_dash(sorted(rec.scopes), ",")
        key_parts.append(
            f"{key_id}|{rec.owner}|{sc_s}|{fmt_opt_str(rec.env)}"
            f"|{fmt_opt_int(rec.max_requests)}|{fmt_opt_int(rec.window_seconds)}"
            f"|{fmt_opt_str(rec.key_type)}"
        )
    return (
        f"ok\tdef={c.default_chain}"
        f"\trl={c.rate_limit_window_s}/{c.rate_limit_max_requests}"
        f"\tchains={join_or_dash(chain_parts, ';')}"
        f"\tkeys={join_or_dash(key_parts, ';')}"
        f"\tskip={fmt_endpoints(c.skipped_endpoints)}"
        f"\tuncred={join_or_dash(list(c.uncredentialed_chains), ',')}"
    )


def op_has_cred(f: list[str]) -> str:
    env = parse_env(f, 2)
    return "true" if cfg.provider_has_credentials(f[1], env) else "false"


def op_split_keys(f: list[str]) -> str:
    raw = json.loads(f[1])
    if not isinstance(raw, str):
        raw = ""
    members = adaptive_routing.split_key_members(raw)
    parts = ["<EMPTY>" if m == "" else m for m in members]
    return join_or_dash(parts, "|")


def op_parse(f: list[str]) -> str:
    raw = json.loads(f[1])
    env = parse_env(f, 2)
    try:
        c = cfg.parse_routing_policy(raw, env=env)
        return fmt_config(c)
    except cfg.ConfigError as exc:
        return f"err\t{exc}"


def op_chain_for(f: list[str]) -> str:
    raw = json.loads(f[1])
    model = f[2]
    env = parse_env(f, 3)
    try:
        c = cfg.parse_routing_policy(raw, env=env)
        eps = c.chain_for(model)
        return f"ok\t{fmt_endpoints(eps)}"
    except cfg.ConfigError as exc:
        return f"err\t{exc}"


def op_canonical(f: list[str]) -> str:
    env = parse_env(f, 1)
    try:
        c = cfg.parse_routing_policy(cfg.canonical_fixture(), env=env)
        return fmt_config(c)
    except cfg.ConfigError as exc:
        return f"err\t{exc}"


def main() -> int:
    out: list[str] = []
    for raw in sys.stdin.read().splitlines():
        if not raw or raw.startswith("#"):
            continue
        f = raw.split("\t")
        op = f[0]
        if op == "has_cred":
            out.append(op_has_cred(f))
        elif op == "split_keys":
            out.append(op_split_keys(f))
        elif op == "parse":
            out.append(op_parse(f))
        elif op == "chain_for":
            out.append(op_chain_for(f))
        elif op == "canonical":
            out.append(op_canonical(f))
        else:
            out.append(f"unknown {op}")
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Reference side of the registry parity harness (upstream adaptive_engine/registry.py, unchanged copy in
reference/python/adaptive_engine/registry.py).

Only the clock is stubbed: `registry.datetime` is replaced by a fake whose `now()` returns the script's instant
(UTC), so the default timestamps (`learned_at`, `last_updated`, and the preloaded profiles) are deterministic.
The op script sets the instant with `clock`. Output format: see registry_harness.blood.
"""
import datetime as _dt
import os
import sys
import types
from datetime import UTC, timedelta
from datetime import datetime as _RealDT

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

CLOCK = {"dt": _RealDT(1970, 1, 1, tzinfo=UTC)}


class _FakeDT(_RealDT):
    @classmethod
    def now(cls, tz=None):
        return CLOCK["dt"]


_fake_module = types.SimpleNamespace(datetime=_FakeDT, UTC=UTC)

from adaptive_engine import registry as R  # noqa: E402  (upstream, unchanged; clock replaced below)

R.datetime = _fake_module


def csv_list(v):
    return [] if v == "-" else v.split(",")


def list_text(platforms):
    return "names=" + ("-" if not platforms else ",".join(p.name for p in platforms))


def profile_text(p):
    return "|".join([
        p.name,
        p.display_name,
        p.category,
        p.status,
        p.pricing_tier,
        p.learned_at.isoformat(),
        p.last_updated.isoformat(),
        repr(p.success_rate),
        ",".join(p.auth_methods) or "-",
        ",".join(p.capabilities) or "-",
        ",".join(p.deploy_methods) or "-",
        p.docs_url,
        p.sdk_code,
    ])


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    reg = R.PlatformRegistry()
    out = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        if op == "clock":
            CLOCK["dt"] = _RealDT(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=int(f[1]))
            out.append("clock")
        elif op == "new":
            reg = R.PlatformRegistry()
            out.append("new")
        elif op == "reg":
            p = R.PlatformProfile(
                name=f[1],
                display_name=f[2],
                category=f[3],
                auth_methods=csv_list(f[5]),
                capabilities=csv_list(f[6]),
                deploy_methods=csv_list(f[7]),
                sdk_code=f[9],
                docs_url=f[8],
                status=f[4],
            )
            reg.register_platform(p)
            out.append("reg=ok")
        elif op == "get":
            p = reg.get_platform(f[1])
            out.append("none" if p is None else profile_text(p))
        elif op == "list":
            out.append(list_text(reg.list_platforms()))
        else:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Reference side of the tower_authz parity harness (upstream tower_authz.py, unchanged).

The upstream module imports `core.monitoring.logging_config.logger`. That package needs the whole
Core app, so this driver stubs only that one module. The DB loader is replaced by a table that the
script fills (`tenant` lines), so the loader is deterministic on both sides.

Script lines: see tower_authz_harness.blood.
"""
import asyncio
import logging
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

_core = types.ModuleType("core")
_mon = types.ModuleType("core.monitoring")
_lc = types.ModuleType("core.monitoring.logging_config")
_lc.logger = logging.getLogger("tower-authz-corpus")
_lc.logger.addHandler(logging.NullHandler())
_lc.logger.propagate = False
sys.modules.update({"core": _core, "core.monitoring": _mon, "core.monitoring.logging_config": _lc})

from tower_pkg import tower_authz as ta  # noqa: E402  (upstream, unchanged)

TABLE: dict = {}


async def loader(tenant_id: str):
    return TABLE.get(tenant_id)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "tenant":
                cats = [] if f[3] == "-" else [c.lower() for c in f[3].split(",")]
                TABLE[f[1]] = ta.TenantPolicy(tenant_id=f[1], status=f[2],
                                              allowed_categories=tuple(cats))
                out.append("")
            elif op == "authz":
                try:
                    p = asyncio.run(ta.authorize_tower_invoke(f[1], f[2], load_tenant=loader))
                    out.append(f"ok {p.tenant_id}")
                except ta.TowerAuthzDenied as e:
                    out.append(f"denied {e}")
            elif op == "category":
                out.append(ta.tool_category(f[1]))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

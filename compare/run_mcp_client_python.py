#!/usr/bin/env python3
"""Reference side of the mcp_client parity harness (upstream mcp_client.py, unchanged).

The copy is reference/python/mcp_pkg/mcp_client.py. Stubbed (I/O the Blood port does not model):
- `core.config.settings`, the logger, and `MCPSecurityGuard.is_safe_url` (always safe here, so the SSRF
  policy is not under test).
- The MCP SDK transports: each transport records its URL and then fails on enter. So `connect_and_discover`
  runs its real endpoint derivation and then raises, which the driver catches.
- `connect_and_discover`, for discover ops only: returns the staged tools, or raises (as a failing server does).
Script lines: see mcp_client_harness.blood.
"""
import asyncio
import logging
import os
import sys
import types
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python", "mcp_pkg"))

_lc = types.ModuleType("core.monitoring.logging_config")
_lc.logger = logging.getLogger("mcp-client-corpus")
_lc.logger.addHandler(logging.NullHandler())
_lc.logger.propagate = False

_settings = SimpleNamespace(env="development", mcp_server_urls=[])
_cfg = types.ModuleType("core.config")
_cfg.settings = _settings


class _Guard:
    @staticmethod
    def is_safe_url(url, enforce_https=False):
        return True


_sec = types.ModuleType("core.plugins.mcp_security")
_sec.MCPSecurityGuard = _Guard
_plugins = types.ModuleType("core.plugins")

CALLS: list = []


class _Transport:
    def __init__(self, tag, url):
        self.tag, self.url = tag, url

    async def __aenter__(self):
        CALLS.append((self.tag, self.url))
        raise RuntimeError("no transport in corpus")

    async def __aexit__(self, *exc):
        return False


class _Session:
    def __init__(self, *a, **k):
        pass


_mcp = types.ModuleType("mcp")
_client = types.ModuleType("mcp.client")
_sess = types.ModuleType("mcp.client.session")
_sess.ClientSession = _Session
_sh = types.ModuleType("mcp.client.streamable_http")
_sh.streamable_http_client = lambda url: _Transport("http", url)
_sse = types.ModuleType("mcp.client.sse")
_sse.sse_client = lambda url: _Transport("sse", url)

sys.modules.update({
    "core": types.ModuleType("core"),
    "core.monitoring": types.ModuleType("core.monitoring"),
    "core.monitoring.logging_config": _lc,
    "core.config": _cfg,
    "core.plugins": _plugins,
    "core.plugins.mcp_security": _sec,
    "mcp": _mcp,
    "mcp.client": _client,
    "mcp.client.session": _sess,
    "mcp.client.streamable_http": _sh,
    "mcp.client.sse": _sse,
})

import mcp_client as M  # noqa: E402  (upstream, unchanged)

REAL_CONNECT = M.MCPRegistryClient.connect_and_discover
STAGED: list = []  # per server: (ok, [(name, tags)])


async def staged_connect(self, url):
    idx = int(url[3:])
    ok, tools = STAGED[idx]
    if not ok:
        raise RuntimeError("discovery failed")
    return [{"name": n, "tags": t} for n, t in tools]


def parse_server(field: str):
    parts = field.split(";")
    tools = []
    for p in parts[1:]:
        name, tags = p.split("=", 1)
        tools.append((name, [] if tags == "-" else tags.split(",")))
    return parts[0] == "ok", tools


def main() -> int:
    text = __import__("sys").stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    client = M.MCPRegistryClient()
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "endpoints":
                CALLS.clear()
                M.MCPRegistryClient.connect_and_discover = REAL_CONNECT
                try:
                    asyncio.run(client.connect_and_discover(f[1]))
                except RuntimeError:
                    pass
                http = [u for t, u in CALLS if t == "http"][0]
                sse = [u for t, u in CALLS if t == "sse"][0]
                out.append(f"http={http} sse={sse}")
            elif op == "discover":
                STAGED[:] = [parse_server(s) for s in f[2:]]
                _settings.mcp_server_urls = [f"srv{i}" for i in range(len(STAGED))]
                M.MCPRegistryClient.connect_and_discover = staged_connect
                names = asyncio.run(client.discover_tools(f[1]))
                out.append(",".join(names) if names else "-")
            else:
                out.append("err")
        except Exception:
            out.append("err")
    __import__("sys").stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

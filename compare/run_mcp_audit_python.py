#!/usr/bin/env python3
"""Reference side of the mcp_audit parity harness (upstream mcp_audit.py, unchanged).

Replaced on the Python side (side effects that the Blood port does not model):
- `core.monitoring.logging_config.logger`: stub module (the real package needs the whole Core app).
- `_schedule_chain_append`: no-op (hash-chain sink is out of scope).
- `uuid.uuid4` and `datetime.now`: return the `id` and `ts` fields of the script line.
- `MCP_SERVER_NAME`: set from the `server` field, or unset when the field is absent.
- `_check_supabase`: leaves the Supabase sink off (it is not connected in the corpus).

Script lines: see mcp_audit_harness.blood.
"""
import json
import logging
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

_core = types.ModuleType("core")
_mon = types.ModuleType("core.monitoring")
_lc = types.ModuleType("core.monitoring.logging_config")
_lc.logger = logging.getLogger("mcp-audit-corpus")
_lc.logger.addHandler(logging.NullHandler())
_lc.logger.propagate = False
sys.modules.update({"core": _core, "core.monitoring": _mon, "core.monitoring.logging_config": _lc})

from audit_pkg import mcp_audit as ma  # noqa: E402  (upstream, unchanged)


class _FakeId:
    value = ""

    def __str__(self):
        return _FakeId.value


class _FakeUUID:
    @staticmethod
    def uuid4():
        return _FakeId()


class _FakeNow:
    value = ""

    def isoformat(self):
        return _FakeNow.value


class _FakeDatetime:
    @staticmethod
    def now(tz=None):
        return _FakeNow()


ma.uuid = _FakeUUID
ma.datetime = _FakeDatetime
ma._schedule_chain_append = lambda entry: None
ma.MCPAuditLogger._check_supabase = lambda self: None

DEFAULTS = {"agent": "unknown", "role": "agent", "provider": "unknown", "hash": "",
            "status": "ok"}


def build(d: dict):
    """Build an entry from the parsed fields, using Python's defaults for absent keys."""
    if "server" in d:
        os.environ["MCP_SERVER_NAME"] = d["server"]
    else:
        os.environ.pop("MCP_SERVER_NAME", None)
    _FakeId.value = d["id"]
    _FakeNow.value = d["ts"]
    return ma.MCPAuditEntry(
        tool_name=d["tool"],
        decision=d["decision"],
        risk_level=d["risk"],
        latency_ms=int(d.get("latency", "0")) / 100,
        error=d.get("error"),
        tenant_id=d.get("tenant"),
        agent_id=d.get("agent", DEFAULTS["agent"]),
        client_role=d.get("role", DEFAULTS["role"]),
        provider=d.get("provider", DEFAULTS["provider"]),
        args_hash=d.get("hash", DEFAULTS["hash"]),
        result_status=d.get("status", DEFAULTS["status"]),
        result_ref=d.get("ref"),
        hitl_required=d.get("hitl", "0") == "1",
        hitl_approver=d.get("approver"),
    )


def parse(parts):
    d = {}
    for f in parts[1:]:
        k, _, v = f.partition("=")
        d[k] = v
    return d


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    logger = ma.MCPAuditLogger()
    for line in text.split("\n"):
        if not line:
            continue
        parts = line.split("\t")
        op = parts[0]
        try:
            if op == "build":
                out.append(json.dumps(build(parse(parts)).to_dict(), ensure_ascii=False))
            elif op == "log":
                entry = build(parse(parts))
                before = len(logger._buffer)
                logger.log(entry)
                # log() appends one row, then flushes when the buffer reaches the threshold.
                if len(logger._buffer) < before + 1:
                    out.append(f"flushed {before + 1}")
                else:
                    out.append("buffered")
            elif op == "flush":
                n = len(logger._buffer)
                logger.flush()
                out.append(f"flushed {n}")
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

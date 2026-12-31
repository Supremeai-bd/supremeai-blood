#!/usr/bin/env python3
"""Reference side of the capability_node parity harness (upstream adaptive_engine/capability_node.py and governed_executor.py,
unchanged; capability_registry.py underneath, unchanged).

The SQLite store, pydantic shim and fake clock are the same as run_capability_registry_python.py. Extra stub: the
bridge handler is a Python callable built from each script line (`ok` returns TEXT, `raise` raises TEXT).
The `record_usage` wrapper logs the calls in order; the real method still runs (metric columns).

The copy is reference/python/adaptive_engine/capability_registry.py. Stubbed here (side effects and I/O the Blood port
does not model, see capability_registry_harness.blood):
- `adaptive_engine._store`: the upstream helpers, backed by a real in-memory SQLite database (the SQL runs for real).
- `pydantic`: a minimal shim for `BaseModel` and `Field` (default and default_factory only; no validation).
  Invalid enum names are still rejected, because the driver converts them with the enum constructor.
- `datetime` inside the upstream module: a fake clock. Every op carries its `now`, and `datetime.now(UTC)` returns it.
- `uuid`: the corpus always passes `capability_id`, so the id generator is never called.
Script lines: see capability_registry_harness.blood. Output: one line per op.
"""
import json
import os
import sqlite3
import sys
import types
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

# --- pydantic shim -------------------------------------------------------------------------------
_MISSING = object()


class _FieldInfo:
    def __init__(self, default=_MISSING, default_factory=None):
        self.default = default
        self.default_factory = default_factory


def _Field(default=_MISSING, *, default_factory=None, **_kw):
    return _FieldInfo(default, default_factory)


class _BaseModel:
    def __init__(self, **kw):
        anns = {}
        for klass in reversed(type(self).__mro__):
            anns.update(getattr(klass, "__annotations__", {}))
        for name in anns:
            if name in kw:
                value = kw[name]
            else:
                d = getattr(type(self), name, _MISSING)
                if isinstance(d, _FieldInfo):
                    value = d.default_factory() if d.default_factory is not None else d.default
                elif d is _MISSING:
                    raise TypeError(f"missing field {name}")
                else:
                    value = d
            setattr(self, name, value)


_pyd = types.ModuleType("pydantic")
_pyd.BaseModel = _BaseModel
_pyd.Field = _Field
sys.modules["pydantic"] = _pyd

# --- store: real SQLite, same helper names as upstream ----------------------------------------
_conn = sqlite3.connect(":memory:")
_conn.row_factory = sqlite3.Row


@contextmanager
def _get_conn():
    yield _conn


def _jdump(v):
    return json.dumps(v)


def _jload(s, default):
    return json.loads(s) if s else default


store = types.ModuleType("adaptive_engine._store")
store.get_conn = _get_conn
store.jdump = _jdump
store.jload = _jload
sys.modules["adaptive_engine._store"] = store

from adaptive_engine import capability_registry as C  # noqa: E402  (upstream, unchanged)

# --- fake clock -------------------------------------------------------------------------------
CLOCK = {"now": "1970-01-01T00:00:00+00:00"}


class _Now:
    def isoformat(self):
        return CLOCK["now"]


class _FakeDatetime:
    @staticmethod
    def now(tz=None):
        return _Now()


C.datetime = _FakeDatetime


import asyncio  # noqa: E402

from adaptive_engine import capability_node as N  # noqa: E402  (upstream, unchanged)
from adaptive_engine import governed_executor as G  # noqa: E402  (upstream, unchanged)

USAGE: list[str] = []
_real_record_usage = C.CapabilityRegistry.record_usage


def _logged_record_usage(self, capability_id, *, success, quality_delta=0.0):
    USAGE.append(f"{capability_id}:{'true' if success else 'false'}")
    return _real_record_usage(self, capability_id, success=success, quality_delta=quality_delta)


C.CapabilityRegistry.record_usage = _logged_record_usage


def opt(v):
    return None if v == "-" else v


def head_text(r):
    if r.ok:
        return f"ok={r.output}"
    return f"fail={r.error_code}|{r.error_message}"


def res_text(r):
    usage = ",".join(USAGE) if USAGE else "-"
    return f"{head_text(r)}|usage={usage}"


def make_cap(cid, sig, tenant):
    return C.Capability(
        capability_id=cid,
        name=f"name-{cid}",
        purpose=f"purpose-{cid}",
        signature=sig,
        tenant_id=tenant,
    )


def ctx_of(f):
    return N.NodeContext(tenant_id=f[3], actor_id="actor", correlation_id="corr", capability=f[2])


def run_op(bridge, reg, line):
    f = line.split("\t")
    op = f[0]
    if op == "reg":
        ok = f[4] == "ok"
        text = f[5]

        def handler(_arg, ok=ok, text=text):
            if ok:
                return text
            raise Exception(text)

        cap = make_cap(f[1], f[2], opt(f[3]))
        try:
            bridge.register(cap, handler)
            return "reg=ok"
        except Exception:
            return "reg=err"
    if op == "creg":
        try:
            reg.register(make_cap(f[1], f[2], opt(f[3])))
            return "creg=ok"
        except Exception:
            return "creg=err"
    if op == "dispatch":
        USAGE.clear()
        r = asyncio.run(bridge.dispatch(f[1], ctx_of(f), {}))
        return res_text(r)
    if op == "exec":
        USAGE.clear()
        events = []

        def sink(event_type, payload):
            events.append("/".join([
                event_type,
                payload["capability"],
                payload["correlation_id"],
                "-" if payload.get("error_code") is None else payload["error_code"],
            ]))

        ex = G.GovernedCapabilityExecutor(bridge=bridge, event_sink=sink)
        r = asyncio.run(ex.execute(f[1], ctx_of(f), {}))
        return "ev=" + ";".join(events) + "|" + res_text(r)
    raise SystemExit(f"unknown op {op}")


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    reg = C.CapabilityRegistry()
    bridge = N.CapabilityNodeBridge(reg)
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        out.append(run_op(bridge, reg, line))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

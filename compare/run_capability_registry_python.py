#!/usr/bin/env python3
"""Reference side of the capability_registry parity harness (upstream adaptive_engine/capability_registry.py, unchanged).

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


def fmt(c) -> str:
    def opt(v):
        return "-" if v is None else v

    return "|".join([
        c.capability_id,
        c.lifecycle_state.value,
        c.runtime_tier.value,
        c.updated_at,
        opt(c.promoted_at),
        opt(c.archived_at),
    ])


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    reg = C.CapabilityRegistry()
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "reg":
                # reg <id> <signature> <state> <tier> <tenant|-> <now>
                _, cid, sig, state, tier, tenant, now = f
                CLOCK["now"] = now
                cap = C.Capability(
                    capability_id=cid,
                    name=f"name-{cid}",
                    purpose=f"purpose-{cid}",
                    signature=sig,
                    lifecycle_state=C.CapabilityLifecycleState(state),
                    runtime_tier=C.CapabilityRuntimeTier(tier),
                    tenant_id=None if tenant == "-" else tenant,
                    created_at=now,
                    updated_at=now,
                )
                reg.register(cap)
                out.append("ok")
            elif op == "get":
                c = reg.get(f[1])
                out.append("none" if c is None else fmt(c))
            elif op == "sig":
                c = reg.find_by_signature(f[1])
                out.append("none" if c is None else c.capability_id)
            elif op == "trans":
                # trans <id> <to_state> <now>
                CLOCK["now"] = f[3]
                out.append(fmt(reg.transition(f[1], C.CapabilityLifecycleState(f[2]))))
            elif op == "promote":
                CLOCK["now"] = f[2]
                out.append(fmt(reg.promote(f[1])))
            elif op == "archive":
                CLOCK["now"] = f[2]
                out.append(fmt(reg.archive(f[1])))
            elif op == "delete":
                out.append("true" if reg.delete(f[1]) else "false")
            elif op == "new":
                # Clear the shared table for the list section; the registry object is rebuilt on top of it.
                _conn.execute(f"DELETE FROM {C.CapabilityRegistry.TABLE}")
                reg = C.CapabilityRegistry()
                out.append("ok")
            elif op == "regx":
                # regx <id> <signature> <state> <tier> <tenant|-> <now> <category> <owner>
                _, cid, sig, state, tier, tenant, now, category, owner = f
                CLOCK["now"] = now
                cap = C.Capability(
                    capability_id=cid,
                    name=f"name-{cid}",
                    purpose=f"purpose-{cid}",
                    signature=sig,
                    category=category,
                    owner=owner,
                    lifecycle_state=C.CapabilityLifecycleState(state),
                    runtime_tier=C.CapabilityRuntimeTier(tier),
                    tenant_id=None if tenant == "-" else tenant,
                    created_at=now,
                    updated_at=now,
                )
                reg.register(cap)
                out.append("ok")
            elif op == "list":
                # list <state|~> <category|~> <tier|~> <owner|~> <tenant|~> <limit>   (negative limit: every row)
                kw = {}
                if f[1] != "~":
                    kw["state"] = C.CapabilityLifecycleState(f[1])
                if f[2] != "~":
                    kw["category"] = f[2]
                if f[3] != "~":
                    kw["runtime_tier"] = C.CapabilityRuntimeTier(f[3])
                if f[4] != "~":
                    kw["owner"] = f[4]
                if f[5] != "~":
                    kw["tenant_id"] = f[5]
                rows = reg.list(limit=int(f[6]), **kw)
                out.append(";".join(fmt(c) for c in rows) or "-")
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

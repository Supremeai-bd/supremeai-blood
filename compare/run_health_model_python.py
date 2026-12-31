#!/usr/bin/env python3
"""Reference side of the health_model parity harness (upstream adaptive_engine/health_model.py, unchanged).

The copy is reference/python/adaptive_engine/health_model.py; the canonical vocabulary is
reference/python/core_contracts/canonical_status.py (also unchanged). Stubbed here (not under test in this slice):
- `pydantic`: a minimal shim for `BaseModel` and `Field` (defaults only, no validation).
- `adaptive_engine._store`: an in-memory SQLite connection, so `HealthAggregator.__init__` (schema) runs for real.
- `datetime` inside the upstream module: fixed, so `captured_at` default factories are deterministic.
- `all_latest()`: replaced per instance by the driver's latest-per-resource map. The SQL that picks the latest
  row per resource is NOT in this slice (see health_model_harness.blood). Everything else runs upstream code:
  `composite_status`, `top_memory_consumers`, `detect_memory_regression`, `normalize_health_status`.
- `record()` (SQL insert plus the deployment-correlation branch) is not driven here.

Script lines (TAB-separated). Memory is passed in milli-MB (integer thousandths), see the header of health_model.blood:
  norm<TAB>TEXT                       -> norm=<canonical wire value> | norm=err
  reset                               -> reset
  snap<TAB>RID<TAB>STATUS<TAB>MEM     -> ok | err ; MEM is milli-MB or "-" (None). Removes RID if present, then appends it (last-update order).
  composite                           -> composite=<canonical wire value>   (unknown when empty)
  consumers<TAB>LIMIT                 -> consumers=RID:MEM,... | consumers=none
  regress<TAB>BASE_MILLI<TAB>TOL_PCT  -> regress=RID:CUR:HUNDREDTHS,... | regress=none | exception=ZeroDivisionError
Output: one line per op.
"""
import importlib.util
import json
import os
import sqlite3
import sys
import types
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "reference", "python")
sys.path.insert(0, REF)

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

# --- core.contracts.canonical_status: the upstream file, loaded by path --------------------------
_spec = importlib.util.spec_from_file_location(
    "core.contracts.canonical_status", os.path.join(REF, "core_contracts", "canonical_status.py")
)
CS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CS)
for name in ("core", "core.contracts"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["core.contracts.canonical_status"] = CS

# --- adaptive_engine._store: real in-memory SQLite, same helper names as upstream ------------------
_conn = sqlite3.connect(":memory:")
_conn.row_factory = sqlite3.Row


@contextmanager
def _get_conn():
    yield _conn


store = types.ModuleType("adaptive_engine._store")
store.get_conn = _get_conn
store.jdump = lambda v: json.dumps(v)
store.jload = lambda s, default: json.loads(s) if s else default
sys.modules["adaptive_engine._store"] = store

from adaptive_engine import health_model as H  # noqa: E402  (upstream, unchanged)

# --- fixed clock for the default factories -------------------------------------------------------
FIXED_NOW = "1970-01-01T00:00:00+00:00"


class _Now:
    def isoformat(self):
        return FIXED_NOW


class _FakeDatetime:
    @staticmethod
    def now(tz=None):
        return _Now()


H.datetime = _FakeDatetime

HealthStatus = CS.HealthStatus


def mb(milli: int) -> float:
    return milli / 1000


def milli(x: float) -> int:
    return round(x * 1000)


def wire(s) -> str:
    return s.value


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    agg = H.HealthAggregator()
    latest: dict = {}  # resource_id -> UnifiedHealth, insertion ordered, replaced in place

    agg.all_latest = lambda: list(latest.values())

    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "norm":
                try:
                    out.append(f"norm={wire(CS.normalize_health_status(f[1]))}")
                except CS.UnknownHealthStatus:
                    out.append("norm=err")
            elif op == "reset":
                latest.clear()
                out.append("reset")
            elif op == "snap":
                _, rid, status, mem = f
                try:
                    st = CS.normalize_health_status(status)
                except CS.UnknownHealthStatus:
                    out.append("err")
                    continue
                cur = None if mem == "-" else mb(int(mem))
                latest.pop(rid, None)  # the port keeps the order of each resource's last update
                latest[rid] = H.UnifiedHealth(resource_id=rid, status=st, memory_current_mb=cur)
                out.append("ok")
            elif op == "composite":
                out.append(f"composite={wire(agg.composite_status())}")
            elif op == "consumers":
                rows = agg.top_memory_consumers(limit=int(f[1]))
                if not rows:
                    out.append("consumers=none")
                else:
                    out.append("consumers=" + ",".join(f"{h.resource_id}:{milli(h.memory_current_mb)}" for h in rows))
            elif op == "regress":
                _, base, tol = f
                regs = agg.detect_memory_regression(mb(int(base)), tolerance=int(tol) / 100)
                if not regs:
                    out.append("regress=none")
                else:
                    out.append(
                        "regress="
                        + ",".join(
                            f"{r['resource_id']}:{milli(r['current_mb'])}:{round(r['ratio'] * 100)}" for r in regs
                        )
                    )
            else:
                out.append("err")
        except ZeroDivisionError:
            out.append("exception=ZeroDivisionError")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

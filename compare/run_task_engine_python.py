#!/usr/bin/env python3
"""Reference side of the task_engine parity harness (upstream adaptive_engine/task_engine.py, unchanged).

The real `TaskEngine` runs against a real SQLite schema. Stubbed (not under test in this slice):
- `pydantic`: a minimal shim for `BaseModel` and `Field` (defaults and default factories; no validation).
- `adaptive_engine._store` / `core.adaptive_engine._store`: one shared in-memory SQLite connection; `jdump` / `jload`
  are the upstream definitions (sorted keys).
- `core.adaptive_engine.correlation.current_correlation`: the `ctx` op sets the audit id and the headers.
- `datetime` inside the upstream module: fixed by the `clock` op (`fromisoformat` is the real one).
- `uuid.uuid4` inside the upstream module: the `submit` op sets the next id ("task-" + 16 hex).
- `result` and `verification_result` are stored as {"text": value}; `plan` as [{"step": name}];
  `artifacts` as [{"name": name}]. The output prints the text or names.
- `success_criteria`, `capability_requirements`, `resource_id`, `capability_id`, and the dict form of `scope` are not
  set or read by any code path in the slice, so they are not in the corpus.

Script lines are TAB-separated; "~" = None; "-" = empty. One output line per op. See task_engine_harness.blood.
"""
import importlib.util
import json
import os
import sqlite3
import sys
import types
from contextlib import contextmanager
from datetime import UTC, timedelta
from datetime import datetime as _RealDT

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

# --- store: one shared in-memory SQLite connection ------------------------------------------------
_conn = sqlite3.connect(":memory:")
_conn.row_factory = sqlite3.Row


@contextmanager
def _get_conn():
    yield _conn


def _jdump(value):
    return json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))


def _jload(value, default=None):
    if not value:
        return default if default is not None else {}
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default if default is not None else {}


_store = types.ModuleType("adaptive_engine._store")
_store.get_conn = _get_conn
_store.jdump = _jdump
_store.jload = _jload
_ae = types.ModuleType("adaptive_engine")
_ae.__path__ = [os.path.join(REF, "adaptive_engine")]
sys.modules["adaptive_engine"] = _ae
sys.modules["adaptive_engine._store"] = _store
# The upstream file imports the `core.` spelling; alias the same store and a correlation stub.
_core = types.ModuleType("core")
_core_ae = types.ModuleType("core.adaptive_engine")
_core_ae.__path__ = []
_core_ae._store = _store
sys.modules["core"] = _core
sys.modules["core.adaptive_engine"] = _core_ae
sys.modules["core.adaptive_engine._store"] = _store

CTX = {"audit": None, "headers": {}}


class _Child:
    def as_headers(self):
        return dict(CTX["headers"])


class _Correlation:
    @property
    def audit_id(self):
        return CTX["audit"]

    def child(self, task_id=None):
        return _Child()


_corr_mod = types.ModuleType("core.adaptive_engine.correlation")
_corr_mod.current_correlation = lambda: _Correlation()
sys.modules["core.adaptive_engine.correlation"] = _corr_mod

from adaptive_engine import task_engine as TE  # noqa: E402  (upstream, unchanged)

# --- clock and uuid -------------------------------------------------------------------------------
CLOCK = {"dt": _RealDT(1970, 1, 1, tzinfo=UTC)}
NEXT_ID = {"hex": "0" * 32}


class _FakeDT(_RealDT):
    @classmethod
    def now(cls, tz=None):
        return CLOCK["dt"]


class _FakeUUID:
    def __init__(self, hexs):
        self.hex = hexs


TE.datetime = _FakeDT
TE.uuid = types.SimpleNamespace(uuid4=lambda: _FakeUUID(NEXT_ID["hex"]))
TE.current_correlation = _corr_mod.current_correlation

ENGINE = {"e": None}


def opt(s):
    return None if s == "~" else s


def text_of(d):
    """Stored {"text": value} -> printed text; empty or absent -> "-" (the port's default)."""
    v = d.get("text", "") if isinstance(d, dict) else ""
    return v if v else "-"


def fmt_record(t):
    names = lambda items, key: ",".join(i[key] for i in items) or "-"  # noqa: E731
    corr = ",".join(f"{k}={v}" for k, v in sorted(t.correlation.items())) or "-"
    return "|".join([
        t.task_id,
        t.goal,
        t.owner.value,
        t.scope,
        t.state.value,
        names(t.plan, "step"),
        names(t.artifacts, "name"),
        text_of(t.result),
        text_of(t.verification_result),
        str(t.retry_count),
        str(t.retry_limit),
        str(t.time_limit_seconds),
        t.risk_level,
        corr,
        t.created_by,
        t.tenant_id or "~",
        t.audit_id or "~",
        t.error or "~",
        t.created_at,
        t.updated_at,
        t.started_at or "~",
        t.completed_at or "~",
    ])


def fmt_opt(t):
    return fmt_record(t) if t is not None else "none"


def fmt_list(ts):
    return ";".join(fmt_record(t) for t in ts) or "-"


def parse_pairs(text):
    if text == "-":
        return {}
    out = {}
    for item in text.split(","):
        k, v = item.split("=", 1)
        out[k] = v
    return out


def main() -> int:
    E = TE.TaskEngine()
    text = sys.stdin.buffer.read().decode("utf-8")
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
            _conn.execute("DELETE FROM ecosystem_tasks")
            E = TE.TaskEngine()
            out.append("new")
        elif op == "ctx":
            CTX["audit"] = opt(f[1])
            CTX["headers"] = parse_pairs(f[2])
            out.append("ctx")
        elif op == "submit":
            NEXT_ID["hex"] = f[1][5:] + "0" * 16
            t = E.submit(
                f[2],
                owner=TE.TaskOwner(f[3]),
                scope=f[4],
                created_by=f[5],
                tenant_id=opt(f[6]),
                risk_level=f[7],
                retry_limit=int(f[8]),
                time_limit_seconds=int(f[9]),
            )
            out.append(fmt_record(t))
        elif op == "get":
            out.append(fmt_opt(E.get(f[1])))
        elif op == "list":
            kw = {}
            if f[1] != "~":
                kw["state"] = TE.TaskState(f[1])
            if f[2] != "~":
                kw["owner"] = TE.TaskOwner(f[2])
            if f[3] != "~":
                kw["tenant_id"] = f[3]
            out.append(fmt_list(E.list(limit=int(f[4]), **kw)))
        elif op == "transition":
            if E.get(f[1]) is None:
                out.append("not_found")
            else:
                try:
                    t = E.transition(f[1], TE.TaskState(f[2]), error=opt(f[3]))
                    out.append(fmt_record(t))
                except TE.TaskStateError:
                    out.append("illegal")
        elif op == "cancel":
            if E.get(f[1]) is None:
                out.append("not_found")
            else:
                t = E.cancel(f[1], reason=opt(f[2]))
                out.append(fmt_record(t))
        elif op == "plan":
            steps = [] if f[2] == "-" else [{"step": s} for s in f[2].split(",")]
            out.append(fmt_opt(E.attach_plan(f[1], steps)))
        elif op == "artifact":
            if E.get(f[1]) is None:
                out.append("not_found")
            else:
                out.append(fmt_record(E.record_artifact(f[1], {"name": f[2]})))
        elif op == "verify":
            out.append(fmt_opt(E.record_verification(f[1], {"text": f[2]})))
        elif op == "deliver":
            out.append(fmt_opt(E.deliver(f[1], {"text": f[2]})))
        else:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

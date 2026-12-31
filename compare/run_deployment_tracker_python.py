#!/usr/bin/env python3
"""Reference side of the deployment_tracker parity harness (upstream adaptive_engine/deployment_tracker.py, unchanged).

The real `DeploymentTracker` runs against a real SQLite schema. Stubbed (not under test in this slice):
- `pydantic`: a minimal shim for `BaseModel` and `Field` (defaults and default factories; no validation).
- `adaptive_engine._store`: one shared in-memory SQLite connection (the upstream helper refuses SQLite outside
  degraded mode); `jdump` / `jload` are the upstream definitions (sorted keys).
- `core.contracts.canonical`: the upstream file, loaded by path (stdlib only).
- `datetime` inside the upstream module: fixed by the `clock` op.
- `uuid.uuid4` inside the upstream module: the `start` op sets the next id; the record id is "dep-" + 16 hex.

Script lines are TAB-separated; "~" = None; "-" = empty list / empty dict. One output line per op.
Output format: see deployment_tracker_harness.blood.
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

    def model_dump(self):
        return {k: getattr(self, k) for k in self.__class__.__annotations__}


_pyd = types.ModuleType("pydantic")
_pyd.BaseModel = _BaseModel
_pyd.Field = _Field
sys.modules["pydantic"] = _pyd

# --- core.contracts.canonical: upstream file, loaded by path --------------------------------------
_spec = importlib.util.spec_from_file_location("core.contracts.canonical", os.path.join(REF, "core_contracts", "canonical.py"))
CANON = importlib.util.module_from_spec(_spec)
for _name in ("core", "core.contracts"):
    sys.modules[_name] = types.ModuleType(_name)
sys.modules["core.contracts.canonical"] = CANON  # before exec: dataclasses looks the module up here
_spec.loader.exec_module(CANON)

# --- adaptive_engine._store: one shared in-memory SQLite connection ---------------------------------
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

from adaptive_engine import deployment_tracker as DT  # noqa: E402  (upstream, unchanged)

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


_uuid = types.SimpleNamespace(uuid4=lambda: _FakeUUID(NEXT_ID["hex"]))
DT.datetime = types.SimpleNamespace(now=_FakeDT.now, UTC=UTC)
DT.uuid = _uuid
DT.DeploymentStatus = CANON.DeploymentStatus

TRACKER = {"t": None}


def opt(s):
    return None if s == "~" else s


def fmt_record(r):
    corr = ",".join(f"{k}={v}" for k, v in sorted(r.correlation.items())) or "-"
    arts = ",".join(f"{a['name']}@{a['uri']}" for a in r.artifacts) or "-"
    return "|".join([
        r.deployment_id,
        r.resource_id,
        r.repository,
        r.commit_sha or "~",
        r.image_digest or "~",
        r.environment,
        r.status.value,
        r.health_after_deploy or "~",
        r.rollback_status or "~",
        r.triggered_by,
        corr,
        arts,
        r.created_at,
        r.updated_at,
        r.completed_at or "~",
    ])


def fmt_list(recs):
    return ";".join(fmt_record(r) for r in recs) or "-"


def parse_pairs(text):
    """`k=v,k2=v2` -> dict (later duplicates win, as in a Python dict literal). `-` -> {}."""
    if text == "-":
        return {}
    out = {}
    for item in text.split(","):
        k, v = item.split("=", 1)
        out[k] = v
    return out


def parse_arts(text):
    if text == "-":
        return []
    out = []
    for item in text.split(","):
        name, uri = item.split("@", 1)
        out.append({"name": name, "uri": uri})
    return out


def main() -> int:
    TRACKER["t"] = DT.DeploymentTracker()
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
            _conn.execute("DELETE FROM ecosystem_deployments")
            TRACKER["t"] = DT.DeploymentTracker()
            out.append("new")
        elif op == "start":
            NEXT_ID["hex"] = f[1][4:] + "0" * 16
            rec = TRACKER["t"].start(
                resource_id=f[2],
                repository=f[3],
                commit_sha=opt(f[4]),
                image_digest=opt(f[5]),
                environment=f[6],
                triggered_by=f[7],
                correlation=parse_pairs(f[8]),
            )
            out.append(fmt_record(rec))
        elif op == "finish":
            rec = TRACKER["t"].finish(
                f[1],
                status=DT.DeploymentStatus(f[2]),
                health_after_deploy=opt(f[3]),
                rollback_status=opt(f[4]),
                artifacts=parse_arts(f[5]),
            )
            out.append(fmt_record(rec) if rec is not None else "none")
        elif op == "get":
            rec = TRACKER["t"].get(f[1])
            out.append(fmt_record(rec) if rec is not None else "none")
        elif op == "by_resource":
            out.append(fmt_list(TRACKER["t"].list_by_resource(f[1], limit=int(f[2]))))
        elif op == "by_commit":
            out.append(fmt_list(TRACKER["t"].list_by_commit(f[1])))
        elif op == "trace":
            tr = TRACKER["t"].trace(f[1])
            out.append("|".join([
                f"commit={tr['commit_sha']}",
                f"count={tr['deployment_count']}",
                "resources=" + (",".join(sorted(tr["resources_affected"])) or "-"),
                "deployments=" + (";".join(
                    fmt_record(DT.DeploymentRecord(**d)) for d in tr["deployments"]
                ) or "-"),
            ]))
        else:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

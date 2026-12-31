#!/usr/bin/env python3
"""Reference side of the source_governance parity harness (upstream adaptive_engine/source_governance.py, unchanged).

The real `SourceGovernance` runs against a real SQLite schema. Float fields (confidence, relevance, freshness) are
passed as thousandths (integers) and divided by 1000: float(n)/1000 is the same double as float("0.n"). Stubbed (not under test in this slice):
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

from adaptive_engine import source_governance as SG  # noqa: E402  (upstream, unchanged)
import sqlite3  # noqa: E402

# --- clock ----------------------------------------------------------------------------------------
CLOCK = {"dt": _RealDT(1970, 1, 1, tzinfo=UTC)}


class _FakeDT(_RealDT):
    @classmethod
    def now(cls, tz=None):
        return CLOCK["dt"]


SG.datetime = _FakeDT
G = {"g": None}


def opt(s):
    return None if s == "~" else s


def fl(x):
    """Float text as Python repr (the harness formats thousandths the same way)."""
    return repr(float(x))


def fmt_src(r):
    return "|".join([
        r["source_id"], r["url"], r["domain"], r["state"], r["category"], r["first_seen_at"], r["last_seen_at"],
    ])


def fmt_policy(p):
    return "|".join([
        p.policy_id, p.name, p.scope, p.scope_value, str(p.decision.value), p.reason or "~",
        str(p.rate_limit_per_minute), str(p.crawl_budget_per_day), str(int(p.requires_approval)),
        ",".join(p.auto_policies_generated) or "-", p.created_by, p.created_at,
    ])


def fmt_learned(i):
    return "|".join([
        i.item_id, i.source_url, i.source_id or "~", str(i.source_type.value), i.title or "~", i.summary or "~",
        i.content_hash or "~", i.retrieved_at, i.source_version or "~", fl(i.confidence), i.cross_check_status,
        i.policy_decision, ",".join(i.capabilities_affected) or "-", fl(i.relevance), fl(i.freshness),
        str(i.usage_count), i.duplicate_of or "~", i.raw_blob_ref or "~",
    ])


def main() -> int:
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
            G["g"] = SG.SourceGovernance()
            for table in ("ecosystem_sources", "ecosystem_source_policies", "ecosystem_learned_items"):
                _conn.execute(f"DELETE FROM {table}")
            out.append("new")
        elif op == "discover":
            cat = opt(f[2])
            r = G["g"].discover(f[1], category=SG.SourceCategory(cat) if cat else None)
            out.append("|".join([r["source_id"], r["url"], str(r["state"].value)]))
        elif op == "sources":
            kw = {}
            if f[1] != "~":
                kw["state"] = f[1]
            if f[2] != "~":
                kw["category"] = f[2]
            rows = G["g"].list_sources(limit=int(f[3]), **kw)
            out.append(";".join(fmt_src(r) for r in rows) or "-")
        elif op == "source":
            r = G["g"].get_source(f[1])
            out.append(fmt_src(r) if r is not None else "none")
        elif op == "transition":
            try:
                r = G["g"].transition_source(f[1], SG.SourceState(f[2]))
                out.append(f"{r['source_id']}|{r['state'].value}|{r['by']}")
            except SG.SourceStateError:
                out.append("error")
        elif op == "allowed":
            out.append("true" if G["g"].is_allowed(f[1]) else "false")
        elif op == "add_policy":
            p = SG.SourcePolicy(
                policy_id=f[1], name=f[2], scope=f[3], scope_value=f[4], decision=SG.SourceState(f[5]),
                reason=opt(f[6]), rate_limit_per_minute=int(f[7]), crawl_budget_per_day=int(f[8]),
                requires_approval=bool(int(f[9])), created_by=f[10], created_at=CLOCK["dt"].isoformat(),
            )
            try:
                out.append(fmt_policy(G["g"].add_policy(p)))
            except sqlite3.IntegrityError:
                out.append("conflict")
        elif op == "policies":
            out.append(";".join(fmt_policy(p) for p in G["g"].list_policies(limit=int(f[1]))) or "-")
        elif op == "match":
            p = G["g"].match_policy(domain=opt(f[1]), category=SG.SourceCategory(f[2]) if f[2] != "~" else None,
                                    provider=opt(f[3]))
            out.append(p.policy_id if p is not None else "none")
        elif op == "delete_policy":
            out.append("true" if G["g"].delete_policy(f[1]) else "false")
        elif op == "record":
            item = SG.LearnedItem(
                item_id=f[1], source_url=f[2], source_id=opt(f[3]), source_type=SG.SourceCategory(f[4]),
                title=opt(f[5]), summary=opt(f[6]), content_hash=opt(f[7]),
                retrieved_at=CLOCK["dt"].isoformat(), confidence=float(f[8]) / 1000, relevance=float(f[9]) / 1000,
                freshness=float(f[10]) / 1000, capabilities_affected=[] if f[11] == "-" else f[11].split(","),
            )
            try:
                out.append(fmt_learned(G["g"].record_learned(item)))
            except sqlite3.IntegrityError:
                out.append("conflict")
        elif op == "learned":
            kw = {}
            if f[3] != "~":
                kw["source_type"] = SG.SourceCategory(f[3])
            rows = G["g"].list_learned(min_confidence=float(f[1]) / 1000, min_relevance=float(f[2]) / 1000, limit=int(f[4]), **kw)
            out.append(";".join(fmt_learned(i) for i in rows) or "-")
        elif op == "delete_learned":
            out.append("true" if G["g"].delete_learned(f[1]) else "false")
        elif op == "prune":
            out.append(str(G["g"].prune_low_value(older_than_days=int(f[1]), min_relevance=float(f[2]) / 1000)))
        else:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Reference side of the learning_loop parity harness (upstream adaptive_engine/learning_loop.py, unchanged).

The copy is reference/python/adaptive_engine/learning_loop.py. Stubbed here (not under test in this slice):
- `pydantic`: a minimal shim for `BaseModel` and `Field` (defaults and default factories; no validation).
- `core.adaptive_engine._store`: an in-memory SQLite database, so every SQL statement runs for real.
- `datetime`: a real `datetime` subclass whose `now()` returns the clock set by the `now` op. `advance_stage`
  stamps `updated_at` from it.
- ids: every signal and opportunity passes its id explicitly (upstream uses uuid4 by default).
- `evidence` JSON is always `[]` in the corpus and is not compared.
- `compute_ewc_loss_penalty` (float maths, test stub) is not run.

Script lines (TAB-separated). "-" means None. One output line per op. See learning_loop_harness.blood.
"""
import json
import os
import sqlite3
import sys
import types
from contextlib import contextmanager
from datetime import datetime as _datetime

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

# --- store: real in-memory SQLite ---------------------------------------------------------------
_conn = sqlite3.connect(":memory:")
_conn.row_factory = sqlite3.Row


@contextmanager
def _get_conn():
    yield _conn


_core = types.ModuleType("core")
_core_ae = types.ModuleType("core.adaptive_engine")
_store = types.ModuleType("core.adaptive_engine._store")
_store.get_conn = _get_conn
_store.jdump = lambda v: json.dumps(v)
_store.jload = lambda s, default: json.loads(s) if s else default
sys.modules["core"] = _core
sys.modules["core.adaptive_engine"] = _core_ae
sys.modules["core.adaptive_engine._store"] = _store

from adaptive_engine import learning_loop as L  # noqa: E402  (upstream, unchanged)

# --- clock ---------------------------------------------------------------------------------------
CLOCK = {"now": "2026-01-01T00:00:00+00:00"}


class _FakeDatetime(_datetime):
    @classmethod
    def now(cls, tz=None):
        return _datetime.fromisoformat(CLOCK["now"])


L.datetime = _FakeDatetime

STAGES = {s.value: s for s in L.LearningStage}


def dash(v):
    return "-" if v is None else v


def opt(v):
    return None if v == "-" else v


def sig_rec(s) -> str:
    return "|".join([
        "sig", s.signal_id, s.kind, s.description, dash(s.user_id), dash(s.capability_hint),
        dash(s.source_url), s.priority, s.detected_at, dash(s.proposed_capability_id),
    ])


def opp_rec(o) -> str:
    return "|".join([
        "opp", o.opportunity_id, o.requirement, dash(o.signal_id), dash(o.source_url), o.usefulness,
        o.feasibility, o.risk, o.cost, o.maintenance, dash(o.reuse_existing_id), dash(o.proposal_id),
        o.stage.value, o.created_at, o.updated_at,
    ])


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    loop = L.LearningLoop()
    out = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "reset":
                _conn.execute(f"DELETE FROM {loop.SIGNAL_TABLE}")
                _conn.execute(f"DELETE FROM {loop.OPP_TABLE}")
                _conn.commit()
                out.append("reset")
            elif op == "now":
                CLOCK["now"] = f[1]
                out.append("now")
            elif op == "sig":
                # sig ID KIND DESC USER|- CAP|- SRC|- PRIO DETECTED PROPCAP|-
                _, sid, kind, desc, user, cap, src, prio, detected, pcap = f
                s = L.EvolutionSignal(
                    signal_id=sid, kind=kind, description=desc, user_id=opt(user),
                    capability_hint=opt(cap), source_url=opt(src), priority=prio,
                    detected_at=detected, proposed_capability_id=opt(pcap),
                )
                try:
                    loop.record_signal(s)
                    out.append("ok|" + sig_rec(s))
                except sqlite3.IntegrityError:
                    out.append("integrity_error")
            elif op == "lsig":
                # lsig LIMIT USER|-
                _, limit, user = f
                rows = loop.list_signals(limit=int(limit), user_id=opt(user))
                out.append("sigs=" + ",".join(r.signal_id for r in rows) if rows else "sigs=none")
            elif op == "opp":
                # opp ID REQ SIG|- SRC|- USEF FEAS RISK COST MAINT REUSE|- PROP|- STAGE CREATED UPDATED
                _, oid, req, sig, src, usef, feas, risk, cost, maint, reuse, prop, stage, created, updated = f
                try:
                    st = L.LearningStage(stage)
                except ValueError:
                    out.append("err")
                    continue
                o = L.LearningOpportunity(
                    opportunity_id=oid, requirement=req, signal_id=opt(sig), source_url=opt(src), usefulness=usef,
                    feasibility=feas, risk=risk, cost=cost, maintenance=maint,
                    reuse_existing_id=opt(reuse), proposal_id=opt(prop), stage=st,
                    created_at=created, updated_at=updated,
                )
                try:
                    loop.surface_opportunity(o)
                    out.append("ok|" + opp_rec(o))
                except sqlite3.IntegrityError:
                    out.append("integrity_error")
            elif op == "stage":
                # stage ID TOSTAGE PROP|-
                _, oid, to, prop = f
                try:
                    r = loop.advance_stage(oid, to, proposal_id=opt(prop))
                except L.LearningStageError:
                    out.append("err=invalid_stage")
                    continue
                out.append("none" if r is None else "staged|" + opp_rec(r))
            elif op == "get":
                r = loop.get_opportunity(f[1])
                out.append("none" if r is None else "rec|" + opp_rec(r))
            elif op == "lopp":
                # lopp STAGE|- LIMIT INCLUDE_ARCHIVED(0|1)
                _, stage, limit, arch = f
                st = None if stage == "-" else STAGES[stage]
                rows = loop.list_opportunities(stage=st, limit=int(limit), include_archived=arch == "1")
                out.append("opps=" + ",".join(r.opportunity_id for r in rows) if rows else "opps=none")
            else:
                out.append("err")
        except KeyError:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

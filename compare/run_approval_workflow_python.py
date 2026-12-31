#!/usr/bin/env python3
"""Reference side of the approval_workflow parity harness (upstream adaptive_engine/approval_workflow.py, unchanged).

The copy is reference/python/adaptive_engine/approval_workflow.py. Stubbed here (not under test in this slice):
- `pydantic`: a minimal shim for `BaseModel` and `Field` (defaults and default factories; no validation).
  Invalid enum names are still rejected, because the driver converts them with the enum constructor.
- `adaptive_engine._store`: an in-memory SQLite database, so every SQL statement runs for real.
- `datetime`: a real `datetime` subclass whose `now()` returns the clock set by the `now` op. Cooldown cutoffs
  (`now - 3600s`) and the expiry comparison therefore run the upstream arithmetic.
- `uuid`: every proposal passes `proposal_id`. Decision memory ids are random, so `decisions` output omits them.
- The JSON columns (payload, evidence, cost_estimate, policy_generated) are not compared; see the Blood header.

Script lines (TAB-separated). "-" means None. One output line per op. See approval_workflow_harness.blood.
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

# --- store: real in-memory SQLite, same helper names as upstream -------------------------------
_conn = sqlite3.connect(":memory:")
_conn.row_factory = sqlite3.Row


@contextmanager
def _get_conn():
    yield _conn


_store = types.ModuleType("adaptive_engine._store")
_store.get_conn = _get_conn
_store.jdump = lambda v: json.dumps(v)
_store.jload = lambda s, default: json.loads(s) if s else default
sys.modules["adaptive_engine._store"] = _store

from adaptive_engine import approval_workflow as A  # noqa: E402  (upstream, unchanged)

# --- clock: a real datetime whose now() returns the clock set by the `now` op -----------------
CLOCK = {"now": "2026-01-01T00:00:00+00:00"}


class _FakeDatetime(_datetime):
    @classmethod
    def now(cls, tz=None):
        return _datetime.fromisoformat(CLOCK["now"])


A.datetime = _FakeDatetime

PRIORITIES = {p.value: p for p in A.ProposalPriority}
KINDS = {k.value: k for k in A.ProposalKind}
STATES = {s.value: s for s in A.ApprovalProposalState}


def dash(v):
    return "-" if v is None else v


def opt(v):
    return None if v == "-" else v


def rec(p) -> str:
    return "|".join([
        p.proposal_id, p.kind.value, p.priority.value, p.state.value, dash(p.dedup_key),
        dash(p.resolved_by), dash(p.resolved_at), dash(p.decision_reason), p.created_at, p.expires_at,
    ])


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    wf = A.ApprovalWorkflow()
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "reset":
                _conn.execute("DELETE FROM ecosystem_proposals")
                _conn.execute("DELETE FROM ecosystem_decision_memory")
                _conn.commit()
                out.append("reset")
            elif op == "now":
                CLOCK["now"] = f[1]
                out.append("now")
            elif op == "prop":
                # prop PID KIND PRIORITY RISK DEDUP|- TENANT|- CREATED EXPIRES TITLE
                _, pid, kind, prio, risk, dedup, tenant, created, expires, title = f
                try:
                    p = A.ApprovalProposal(
                        proposal_id=pid, kind=KINDS[kind], title=title, description="d",
                        priority=PRIORITIES[prio], risk_level=risk, dedup_key=opt(dedup),
                        tenant_id=opt(tenant), created_at=created, expires_at=expires,
                    )
                except KeyError:
                    out.append("err")
                    continue
                try:
                    res = wf.propose(p)
                except sqlite3.IntegrityError:
                    out.append("integrity_error")
                    continue
                if res is p:
                    mode = "stored"
                elif res.state == A.ApprovalProposalState.SUPERSEDED:
                    mode = "suppressed"
                else:
                    mode = "reused"
                out.append(f"{mode}|" + rec(res))
            elif op == "decide":
                # decide PID DECISION BY REASON|- SCOPE|-
                _, pid, dec, by, reason, scope = f
                try:
                    d = A.ApprovalDecision(
                        proposal_id=pid, decision=STATES[dec], resolved_by=by,
                        reason=opt(reason), policy_scope=opt(scope),
                    )
                except KeyError:
                    out.append("err")
                    continue
                try:
                    res = wf.decide(d)
                    out.append("decided|" + rec(res))
                except KeyError:
                    out.append("err=not_found")
                except ValueError as exc:
                    msg = str(exc)
                    if msg == "proposal_expired":
                        out.append("err=proposal_expired")
                    elif "already resolved" in msg:
                        out.append("err=already_resolved")
                    else:
                        out.append(f"err=value:{msg}")
            elif op == "execute":
                _, pid, by = f
                res = wf.mark_executed(pid, executed_by=by)
                out.append("none" if res is None else "executed|" + rec(res))
            elif op == "get":
                res = wf.get(f[1])
                out.append("none" if res is None else "rec|" + rec(res))
            elif op == "pending":
                kw = {}
                for tok in f[1:]:
                    k, _, v = tok.partition("=")
                    if k == "kind":
                        kw["kind"] = KINDS[v]
                    elif k == "priority":
                        kw["priority"] = PRIORITIES[v]
                    elif k == "tenant_id":
                        kw["tenant_id"] = v
                    elif k == "limit":
                        kw["limit"] = int(v)
                rows = wf.list_pending(**kw)
                out.append("pending=" + ",".join(p.proposal_id for p in rows) if rows else "pending=none")
            elif op == "decisions":
                kw = {}
                for tok in f[1:]:
                    k, _, v = tok.partition("=")
                    if k == "dedup_key":
                        kw["dedup_key"] = v
                    elif k == "proposal_id":
                        kw["proposal_id"] = v
                    elif k == "limit":
                        kw["limit"] = int(v)
                rows = wf.list_decisions(**kw)
                if not rows:
                    out.append("decisions=none")
                else:
                    out.append("decisions=" + ",".join(
                        f"{r['proposal_id']}:{r['decision']}:{r['time']}" for r in rows))
            elif op == "requires":
                _, risk, kind = f
                out.append("true" if wf.requires_approval(risk, KINDS[kind]) else "false")
            else:
                out.append("err")
        except KeyError:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

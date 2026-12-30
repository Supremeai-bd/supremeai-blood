#!/usr/bin/env python3
"""Reference side of the governance parity harness (upstream adaptive_engine/governance.py, unchanged).

The copy lives in reference/python/adaptive_engine/ (the upstream package name, only this file).
Stubbed here (side effects the Blood port does not model):
- `adaptive_engine._store` (SQLite connection helpers): a no-op connection.
- `GovernanceEngine._ensure_schema` and `GovernanceEngine._record`: no-ops (the decision log is out of scope).

Budget amounts and limits are integers in the corpus. Python float fields print as integers.
Script lines: see governance_harness.blood.
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))


class _NoopConn:
    def execute(self, *a, **k):
        return self

    def fetchall(self):
        return []

    def commit(self):
        pass


class _NoopCtx:
    def __enter__(self):
        return _NoopConn()

    def __exit__(self, *exc):
        return False


store = types.ModuleType("adaptive_engine._store")
store.get_conn = lambda: _NoopCtx()
store.jdump = lambda v: "{}"
store.jload = lambda s, d: d
sys.modules["adaptive_engine._store"] = store

from adaptive_engine import governance as G  # noqa: E402  (upstream, unchanged)

G.GovernanceEngine._ensure_schema = lambda self: None
G.GovernanceEngine._record = lambda self, *a, **k: None

FIELD = {
    "TIME": "time_seconds", "MEMORY": "memory_mb", "COMPUTE": "compute_units",
    "DEPENDENCY": "dependency_depth", "CRAWL": "crawl_pages",
    "CAPABILITY_CREATION": "capability_creation_count", "RETRY": "retry_count",
    "DEPLOYMENT": "deployment_count",
}


def n(x) -> str:
    return str(int(x))


def b(x) -> str:
    return "true" if x else "false"


def kind(name: str):
    return G.BudgetKind(name)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    eng = G.GovernanceEngine(budgets=G.Budgets())
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "classify":
                ctx = {"requires_approval": f[3] == "1", "external": f[4] == "1"}
                if f[2] != "-":
                    ctx["risk_level"] = f[2]
                out.append(eng.classify(f[1], context=ctx).value)
            elif op == "authorize":
                ctx = {"requires_approval": f[3] == "1", "external": f[4] == "1"}
                if f[2] != "-":
                    ctx["risk_level"] = f[2]
                use = {}
                if f[5] != "-":
                    for part in f[5].split(","):
                        k, _, a = part.partition("=")
                        use[kind(k)] = int(a)
                d = eng.authorize(f[1], context=ctx, budget_use=use)
                rem = ",".join(f"{k}={n(v)}" for k, v in d.remaining_budget.items())
                out.append(f"allowed={b(d.allowed)} risk={d.risk_level.value} reason={d.reason} "
                           f"budget={b(d.budget_check_passed)} approval={b(d.requires_approval)} "
                           f"remaining={rem}")
            elif op == "use":
                out.append(b(eng.record_budget_use(kind(f[1]), int(f[2]))))
            elif op == "limit":
                setattr(eng.budgets, FIELD[f[1]], int(f[2]))
                out.append("ok")
            elif op == "summary":
                out.append(",".join(
                    f"{s['kind']}={n(s['limit'])}/{n(s['used'])}/{n(s['remaining'])}"
                    for s in eng.budget_summary()))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Reference side of the mcp_skeleton parity harness (upstream adaptive_engine/mcp_skeleton.py, unchanged).

The copy is reference/python/adaptive_engine/mcp_skeleton.py. Stubbed here (not under test in this slice):
- `adaptive_engine._store` (governance's SQLite helpers): a no-op connection, as in the governance driver.
- The resource, deployment and task registries are the real upstream modules on the same in-memory SQLite
  (list_resources, get_resource, get_kaggle_quota, get_deployment and get_task_status run for real).
  The task engine's `core.adaptive_engine` imports are aliased to the same store; its correlation context is a stub with no headers. `core.contracts.canonical` is
  loaded from the upstream file; the deployment module's clock and uuid are fixed by the seed ops. The health registry
  and `adaptive_engine.correlation.current_correlation` stay inert objects. The capability registry is the real upstream module on a real in-memory SQLite table: the
  registry-backed OBSERVE/ANALYZE handlers (get_capabilities, find_capability, detect_capability_gap) run for real.
- Ties in search order: the corpus gives every capability a distinct usage_count, so the order is total. The
  driver reports any tie on stderr (UB-158 would make the order depend on SQLite).
- `adaptive_engine.governance` is the real upstream module. ACT operations reach its `authorize` call with
  keyword arguments it does not accept (UB-016), so the TypeError is the real behaviour.
Script lines: see mcp_skeleton_harness.blood. One output line per op.
"""
import asyncio
import datetime as _pydt
import importlib.util
import json
import os
import sqlite3
import sys
import types
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))


# --- pydantic shim (the capability registry uses BaseModel and Field) ---------------------------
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
        return dict(vars(self))


_pyd = types.ModuleType("pydantic")
_pyd.BaseModel = _BaseModel
_pyd.Field = _Field
sys.modules["pydantic"] = _pyd

# --- store: real in-memory SQLite shared by the capability registry (governance never reaches its SQL here)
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


class _Inert:
    pass


def _inert_getter(*a, **k):
    return _Inert()


class _Correlation:
    def as_headers(self):
        return {}


def _current_correlation():
    return _Correlation()


# core.contracts.canonical and canonical_status: loaded from upstream files (stdlib only).
for _name in ("core", "core.contracts"):
    sys.modules[_name] = types.ModuleType(_name)
_canon_spec = importlib.util.spec_from_file_location(
    "core.contracts.canonical", os.path.join(HERE, "..", "reference", "python", "core_contracts", "canonical.py"))
_CANON = importlib.util.module_from_spec(_canon_spec)
sys.modules["core.contracts.canonical"] = _CANON
_canon_spec.loader.exec_module(_CANON)

_cstatus_spec = importlib.util.spec_from_file_location(
    "core.contracts.canonical_status",
    os.path.join(HERE, "..", "reference", "python", "core_contracts", "canonical_status.py"),
)
_CSTATUS = importlib.util.module_from_spec(_cstatus_spec)
sys.modules["core.contracts.canonical_status"] = _CSTATUS
_cstatus_spec.loader.exec_module(_CSTATUS)

for mod_name, attrs in {
    "adaptive_engine.correlation": {"current_correlation": _current_correlation},
}.items():
    m = types.ModuleType(mod_name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[mod_name] = m

# task_engine imports `core.adaptive_engine.*`: alias them to the same store, and give it an inert correlation context.
sys.modules["core.adaptive_engine"] = types.ModuleType("core.adaptive_engine")
sys.modules["core.adaptive_engine._store"] = store


class _TaskCorrelation:
    audit_id = None

    def child(self, task_id=None):
        return self

    def as_headers(self):
        return {}


_task_corr = types.ModuleType("core.adaptive_engine.correlation")
_task_corr.current_correlation = lambda: _TaskCorrelation()
sys.modules["core.adaptive_engine.correlation"] = _task_corr

from adaptive_engine import governance as _gov  # noqa: E402,F401  (upstream, unchanged)
from adaptive_engine import capability_registry as C  # noqa: E402  (upstream, unchanged)
from adaptive_engine import resource_registry as R  # noqa: E402  (upstream, unchanged)
from adaptive_engine import health_model as H  # noqa: E402  (upstream, unchanged)
from adaptive_engine import deployment_tracker as D  # noqa: E402  (upstream, unchanged)
from adaptive_engine import task_engine as TE  # noqa: E402  (upstream, unchanged)
from adaptive_engine import mcp_skeleton as S  # noqa: E402  (upstream, unchanged)

# --- adapter stubs (identical to run_resource_registry_python.py) -------------------------------
_stubs = types.ModuleType("stubs")


class _Common(R.BaseProviderAdapter):
    async def list_resources(self):
        return []

    async def get_resource(self):
        return {}

    async def get_health(self):
        return {"status": "healthy"}

    async def get_metrics(self):
        return {}

    async def get_logs(self, *, limit=100, level=None):
        return []

    async def get_deployment(self):
        return None


class _Full(_Common):
    async def restart(self):
        return {"restarted": True}

    async def deploy(self, *, commit_sha=None):
        return {"deployed": commit_sha or "none"}

    async def rollback(self, *, deployment_id):
        return {"rolled_back": deployment_id}


class _Base(_Common):
    pass


class _Boom(_Full):
    async def restart(self):
        raise RuntimeError("boom")


_stubs.Full = _Full
_stubs.Base = _Base
_stubs.Boom = _Boom
sys.modules["stubs"] = _stubs

ADAPTER_PATHS = {
    "FULL": "stubs.Full",
    "BASE": "stubs.Base",
    "BOOM": "stubs.Boom",
    "UNRESOLVED": "stubs.Missing",
}

CLOCK = {"now": "1970-01-01T00:00:00+00:00"}


class _Now:
    def isoformat(self):
        return CLOCK["now"]


class _FakeDatetime:
    @staticmethod
    def now(tz=None):
        return _Now()


C.datetime = _FakeDatetime
D.datetime = _FakeDatetime  # deployment records take their created_at / updated_at from the fixed clock


class _FakeUUID:
    def __init__(self, hexs):
        self.hex = hexs


DEP_ID = {"hex": "0" * 32}  # the next deployment id: "dep-" + the first 16 hex of this value
D.uuid = types.SimpleNamespace(uuid4=lambda: _FakeUUID(DEP_ID["hex"]))
TE.datetime = _FakeDatetime  # task records take their created_at / updated_at from the fixed clock
TASK_ID = {"hex": "0" * 32}  # the next task id: "task-" + the first 16 hex of this value
TE.uuid = types.SimpleNamespace(uuid4=lambda: _FakeUUID(TASK_ID["hex"]))


def _iso(sec: str) -> str:
    return _pydt.datetime.fromtimestamp(int(sec), _pydt.timezone.utc).isoformat()


def _sec(iso: str) -> int:
    return int(_pydt.datetime.fromisoformat(iso).timestamp())


def _tilde(x) -> str:
    return "~" if x is None else x


def drow(d: dict) -> str:
    """Deployment row: ID|RESOURCE|REPOSITORY|COMMIT|ENVIRONMENT|STATUS|HEALTH|ROLLBACK|TRIGGERED|CREATED|UPDATED|COMPLETED
    (timestamps as epoch seconds, ~ for unset). Correlation and artifacts are JSON columns and are not rendered."""
    completed = "~" if d["completed_at"] is None else str(_sec(d["completed_at"]))
    return "|".join([
        d["deployment_id"], d["resource_id"], d["repository"], _tilde(d["commit_sha"]), d["environment"],
        _value(d["status"]), _tilde(d["health_after_deploy"]), _tilde(d["rollback_status"]), d["triggered_by"],
        str(_sec(d["created_at"])), str(_sec(d["updated_at"])), completed,
    ])
INSERTED: list[str] = []  # capability ids in insertion order since the last `new`


def parse_args(tokens):
    out = {}
    for t in tokens:
        k, _, v = t.partition("=")
        out[k] = v
    return out


def _value(x):
    return getattr(x, "value", x)


def crow(d: dict) -> str:
    """Capability row: ID|STATE|CATEGORY|USAGE|RATE_M|QUALITY_M (rate and quality rounded half up to thousandths)."""
    rate_m = int(d["success_rate"] * 1000 + 0.5)
    quality_m = int(d["quality_score"] * 1000 + 0.5)
    return f"{d['capability_id']}|{_value(d['lifecycle_state'])}|{d['category']}|{d['usage_count']}|{rate_m}|{quality_m}"


def check_order(rows: list[dict], op: str) -> None:
    """The port orders by usage_count DESC, quality_score DESC. Report a tie or a mismatch on stderr."""
    keys = [(-d["usage_count"], -d["quality_score"]) for d in rows]
    for a, b in zip(keys, keys[1:]):
        if a == b:
            print(f"TIE in {op}", file=sys.stderr)
    if op == "find_capability" and keys != sorted(keys):
        print(f"ORDER MISMATCH in {op}", file=sys.stderr)


def rrow(d: dict) -> str:
    """Resource row: ID|NAME|PROVIDER|ENVIRONMENT|STATE|OWNER|TENANT (TENANT '-' when unset)."""
    tenant = "-" if d["tenant_id"] is None else d["tenant_id"]
    return (f"{d['resource_id']}|{d['name']}|{_value(d['provider'])}|{d['environment']}|"
            f"{_value(d['state'])}|{d['owner']}|{tenant}")


def trow(d: dict) -> str:
    """Task row: ID|GOAL|OWNER|SCOPE|STATE|RISK|TENANT|CREATED|UPDATED|COMPLETED (epoch seconds, ~ for unset).
    Plan, artifacts, result, verification and correlation are JSON columns and are not rendered."""
    completed = "~" if d["completed_at"] is None else str(_sec(d["completed_at"]))
    return "|".join([
        d["task_id"], d["goal"], _value(d["owner"]), d["scope"], _value(d["state"]), d["risk_level"],
        _tilde(d["tenant_id"]), str(_sec(d["created_at"])), str(_sec(d["updated_at"])), completed,
    ])


def hrow(d: dict) -> str:
    mem = "-" if d["memory_current_mb"] is None else str(int(round(d["memory_current_mb"] * 1000)))
    return f"{d['resource_id']}|{_value(d['status'])}|{mem}"


def render_control_result(op: str, r: dict) -> str:
    if r.get("ok"):
        val = json.dumps(r["result"], separators=(",", ":"), sort_keys=True)
        return f"ok=true op={op} category=observe result=ok:true rid={r['resource_id']} op={r['operation']} val={val}"
    err = r.get("error", "")
    if err == "resource_not_found":
        return f"ok=true op={op} category=observe result=ok:false error=resource_not_found rid={r['resource_id']}"
    if err == "adapter_not_registered":
        return f"ok=true op={op} category=observe result=ok:false error=adapter_not_registered provider={_value(r['provider'])}"
    if err == "not_implemented":
        return f"ok=true op={op} category=observe result=ok:false error=not_implemented detail={r['detail']}"
    if err == "adapter_error":
        return f"ok=true op={op} category=observe result=ok:false error=adapter_error detail={r['detail']}"
    return f"ok=true op={op} category=observe result=ok:false error=operation_not_supported op={r.get('operation', '')}"


def render(op: str, result) -> str:
    """Canonical one-line rendering of what `call` returned or raised."""
    if isinstance(result, BaseException):
        return f"exception={type(result).__name__} op={op}"
    if not result.get("ok"):
        if result["error"] == "handler_error":
            return f"ok=false error=handler_error detail={result['detail']} operation={op}"
        return f"ok=false error={result['error']} operation={result.get('operation', op)}"
    r = result["result"]
    if op == "get_capabilities":
        return f"ok=true op={op} category={result['category']} result={';'.join(crow(d) for d in r) or '-'}"
    if op == "find_capability":
        check_order(r, op)
        return f"ok=true op={op} category={result['category']} result={';'.join(crow(d) for d in r) or '-'}"
    if op == "detect_capability_gap":
        check_order(r["candidates"], op)
        cands = ";".join(crow(d) for d in r["candidates"]) or "-"
        return (f"ok=true op={op} category={result['category']} result=gap_detected={str(r['gap_detected']).lower()} "
                f"candidates={cands} rule={r['rule']}")
    if op == "list_resources":
        return f"ok=true op={op} category={result['category']} result={';'.join(rrow(d) for d in r) or '-'}"
    if op == "get_task_status":
        if isinstance(r, list):
            return f"ok=true op={op} category={result['category']} result={';'.join(trow(d) for d in r) or '-'}"
        return f"ok=true op={op} category={result['category']} result={'null' if r is None else trow(r)}"
    if op == "get_deployment":
        return f"ok=true op={op} category={result['category']} result={';'.join(drow(d) for d in r) or '-'}"
    if op == "get_resource":
        return f"ok=true op={op} category={result['category']} result={'null' if r is None else rrow(r)}"
    if op == "get_kaggle_quota":
        accounts = ";".join(f"{a['resource_id']}|{_value(a['state'])}|{a['name']}" for a in r["accounts"]) or "-"
        return (f"ok=true op={op} category={result['category']} result=accounts_registered={r['accounts_registered']} "
                f"accounts={accounts}")
    if op in ("get_metrics", "get_logs"):
        return render_control_result(op, r)
    if op == "get_health":
        if r is None:
            return f"ok=true op={op} category={result['category']} result=null"
        if "composite" in r:
            rows = ";".join(hrow(d) for d in r["resources"]) or "-"
            return f"ok=true op={op} category={result['category']} result=composite={r['composite']} resources={rows}"
        if "resource_id" in r:
            return f"ok=true op={op} category={result['category']} result=snap:{hrow(r)}"
        val = json.dumps(r, separators=(",", ":"), sort_keys=True)
        return f"ok=true op={op} category={result['category']} result=live:{val}"
    if op == "analyze_resource_usage":
        rows = ";".join(hrow(d) for d in r["top_memory"]) or "-"
        return f"ok=true op={op} category={result['category']} result=composite_status={r['composite_status']} top_memory={rows}"
    if op == "trace_dependency":
        tid = "null" if r["task_id"] is None else r["task_id"]
        parts = [f"task_id={tid}"]
        if "task" in r:
            parts.append(f"task={trow(r['task'])}")
            if "capability" in r:
                parts.append(f"capability={'null' if r['capability'] is None else crow(r['capability'])}")
            if "resource" in r:
                parts.append(f"resource={'null' if r['resource'] is None else rrow(r['resource'])}")
                if "deployments" in r:
                    parts.append(f"deployments={';'.join(drow(d) for d in r['deployments']) or '-'}")
        return f"ok=true op={op} category={result['category']} result={' '.join(parts)}"
    if op == "forecast_capability":
        sig = "null" if r["signal"] is None else r["signal"]
        return (f"ok=true op={op} category={result['category']} result=forecast:{r['forecast']} "
                f"signal={sig} note={r['note']}")
    if op == "correlate_error":
        ref = "null" if r["error_ref"] is None else r["error_ref"]
        return (f"ok=true op={op} category={result['category']} result=error_ref={ref} "
                f"correlations=[] note={r['note']}")
    raise AssertionError(f"op outside the slice: {op}")


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    sk = S.MCPSkeleton()
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        if op == "manifest":
            m = sk.manifest()
            out.append("observe=" + ",".join(m["observe"]) + " analyze=" + ",".join(m["analyze"])
                       + " act=" + ",".join(m["act"]))
            continue
        if op == "new":
            # Empty all tables (the singletons and the skeleton share the same in-memory SQLite connection).
            _conn.execute(f"DELETE FROM {C.CapabilityRegistry.TABLE}")
            _conn.execute(f"DELETE FROM {R.ResourceRegistry.TABLE}")
            _conn.execute(f"DELETE FROM {H.HealthAggregator.TABLE}")
            _conn.execute(f"DELETE FROM {D.DeploymentTracker.TABLE}")
            TE.get_task_engine()  # ensures the schema exists before the delete
            _conn.execute(f"DELETE FROM {TE.TaskEngine.TABLE}")
            sk._resources._adapter_classes.clear()
            INSERTED.clear()
            out.append("ok")
            continue
        if op == "adapter":
            # adapter <provider> <FULL|BASE|BOOM|UNRESOLVED>
            _, prov, kind = f
            sk._resources.register_adapter(R.ProviderKind(prov), ADAPTER_PATHS[kind])
            out.append("ok")
            continue
        if op == "hsnap":
            # hsnap <resource_id> <status> <mem_milli|-> <captured_at>
            _, rid, st_raw, mem_raw, ts = f
            st = H.normalize_health_status(st_raw)
            mem_mb = None if mem_raw == "-" else int(mem_raw) / 1000.0
            sk._health.record(H.UnifiedHealth(
                resource_id=rid, status=st, memory_current_mb=mem_mb, captured_at=ts,
            ))
            out.append("ok")
            continue
        if op == "tasklink":
            # tasklink <task_id> <capability_id|-> <resource_id|->
            _, tid, cid, rid = f
            _conn.execute(
                f"UPDATE {TE.TaskEngine.TABLE} SET capability_id = ?, resource_id = ? WHERE task_id = ?",
                (None if cid == "-" else cid, None if rid == "-" else rid, tid),
            )
            _conn.commit()
            out.append("ok")
            continue
        if op == "dep":
            # dep <id> <resource> <repository> <commit|~> <environment> <triggered_by> <sec>
            _, did, res, repo, commit, env, trig, sec = f
            CLOCK["now"] = _iso(sec)
            DEP_ID["hex"] = did[4:] + "0" * 16
            sk._deployments.start(
                resource_id=res, repository=repo, commit_sha=None if commit == "~" else commit,
                environment=env, triggered_by=trig,
            )
            out.append("ok")
            continue
        if op == "depfin":
            # depfin <id> <status> <health|~> <rollback|~> <sec>
            _, did, st, health, rollback, sec = f
            CLOCK["now"] = _iso(sec)
            sk._deployments.finish(
                did, status=D.DeploymentStatus(st),
                health_after_deploy=None if health == "~" else health,
                rollback_status=None if rollback == "~" else rollback,
                artifacts=[],
            )
            out.append("ok")
            continue
        if op == "task":
            # task <id> <goal> <owner> <scope> <risk> <tenant|-> <sec>
            _, tid, goal, owner, scope, risk, tenant, sec = f
            CLOCK["now"] = _iso(sec)
            TASK_ID["hex"] = tid[5:] + "0" * 16
            TE.get_task_engine().submit(
                goal, owner=TE.TaskOwner(owner), scope=scope, created_by="system",
                tenant_id=None if tenant == "-" else tenant, risk_level=risk,
                retry_limit=TE.DEFAULT_RETRY_LIMIT, time_limit_seconds=TE.DEFAULT_TIME_LIMIT_SECONDS,
            )
            out.append("ok")
            continue
        if op == "res":
            # res <id> <name> <provider> <environment> <state> <owner> <tenant|-> <now>
            _, rid, name, prov, env, st, owner, tenant, now = f
            CLOCK["now"] = now
            S.get_resource_registry().register(R.ResourceRecord(
                resource_id=rid, name=name, provider=R.ProviderKind(prov), environment=env,
                state=R.ResourceState(st), owner=owner, tenant_id=None if tenant == "-" else tenant,
                created_at=now, updated_at=now,
            ))
            out.append("ok")
            continue
        if op == "regx":
            # regx <id> <signature> <state> <tier> <tenant|-> <now> <category> <owner>
            _, cid, sig, state, tier, tenant, now, category, owner = f
            CLOCK["now"] = now
            cap = C.Capability(
                capability_id=cid, name=f"name-{cid}", purpose=f"purpose-{cid}", signature=sig,
                category=category, owner=owner,
                lifecycle_state=C.CapabilityLifecycleState(state),
                runtime_tier=C.CapabilityRuntimeTier(tier),
                tenant_id=None if tenant == "-" else tenant,
                created_at=now, updated_at=now,
            )
            S.get_capability_registry().register(cap)
            INSERTED.append(cid)
            out.append("ok")
            continue
        if op == "usage":
            # usage <id> <success 0|1> <quality_delta in thousandths> <now>
            _, cid, succ, delta_m, now = f
            CLOCK["now"] = now
            c = S.get_capability_registry().record_usage(cid, success=succ == "1", quality_delta=int(delta_m) / 1000)
            out.append(f"{c.capability_id}|{c.usage_count}|{int(c.success_rate * 1000 + 0.5)}|"
                       f"{int(c.quality_score * 1000 + 0.5)}|{c.updated_at}")
            continue
        if op != "call":
            out.append("err")
            continue
        name = f[1]
        args = parse_args(f[2:])
        try:
            result = asyncio.run(sk.call(name, arguments=args))
        except Exception as exc:  # the skeleton lets authorize's TypeError escape `call`
            result = exc
        out.append(render(name, result))
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

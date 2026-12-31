#!/usr/bin/env python3
"""Reference side of the resource_registry parity harness (upstream adaptive_engine/resource_registry.py, unchanged).

The copy is reference/python/adaptive_engine/resource_registry.py. Stubbed here (not under test in this slice):
- `pydantic`: a minimal shim for `BaseModel` and `Field` (defaults and default factories; no validation).
  Invalid enum names are still rejected, because the driver converts them with the enum constructor.
- `adaptive_engine._store`: an in-memory SQLite database, so every SQL statement of the registry runs for real.
- `datetime` inside the upstream module: a fake clock. Each op carries its `now` where the upstream code reads it.
- `uuid`: every registration passes `resource_id`, so the id generator is never called.
- Adapters: `control()` resolves a dotted path with the real `importlib`. The path `stubs.Full` / `stubs.Base` /
  `stubs.Boom` points at the classes below; `stubs.Missing` (AttributeError) and `nopkg.X` (ImportError) both
  resolve to None, as upstream does. The stub bodies are the behaviour the Blood port reproduces
  (see resource_registry_harness.blood).

Script lines (TAB-separated). "-" means None. `reset` empties the table (adapter registrations persist). One output line per op. See resource_registry_harness.blood for
the exact formats.
"""
import asyncio
import importlib.util  # noqa: F401  (resolve_adapter uses importlib.import_module)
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

from adaptive_engine import resource_registry as R  # noqa: E402  (upstream, unchanged)

# --- fake clock -----------------------------------------------------------------------------------
CLOCK = {"now": "1970-01-01T00:00:00+00:00"}


class _Now:
    def isoformat(self):
        return CLOCK["now"]


class _FakeDatetime:
    @staticmethod
    def now(tz=None):
        return _Now()


R.datetime = _FakeDatetime

# --- adapter stubs (dotted paths stubs.Full / stubs.Base / stubs.Boom) ----------------------------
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


class Full(_Common):
    async def restart(self):
        return {"restarted": True}

    async def deploy(self, *, commit_sha=None):
        return {"deployed": commit_sha or "none"}

    async def rollback(self, *, deployment_id):
        return {"rolled_back": deployment_id}


class Base(_Common):
    """Inherits the NotImplementedError restart / deploy / rollback from BaseProviderAdapter."""


class Boom(Full):
    async def restart(self):
        raise RuntimeError("boom")


_stubs.Full = Full
_stubs.Base = Base
_stubs.Boom = Boom
sys.modules["stubs"] = _stubs

PROVIDERS = {p.value: p for p in R.ProviderKind}
STATES = {s.value: s for s in R.ResourceState}


def dash(v):
    return "-" if v is None else v


def fmt(r) -> str:
    return "|".join([
        r.resource_id, r.name, r.provider.value, r.type, r.environment,
        dash(r.repository), dash(r.deployment_id), dash(r.region), r.state.value,
        r.owner, dash(r.tenant_id), r.created_at, r.updated_at,
    ])


def opt(v):
    return None if v == "-" else v


def parse_provider(v):
    return PROVIDERS[v]  # KeyError -> "err" (invalid enum name)


def parse_state(v):
    return STATES[v]


def adapter_path(kind: str) -> str:
    return {"full": "stubs.Full", "base": "stubs.Base", "boom": "stubs.Boom",
            "missing": "stubs.Missing", "noimport": "nopkg.Missing"}[kind]


def control_line(reg, rid, op, payload):
    try:
        res = asyncio.run(reg.control(rid, op, payload=payload))
    except Exception as exc:  # pragma: no cover - upstream control() catches everything it expects
        return f"exception={type(exc).__name__}"
    if res.get("ok"):
        return "ok=true op={} rid={} result={}".format(
            op, res["resource_id"], json.dumps(res["result"], separators=(",", ":"), sort_keys=True))
    err = res["error"]
    if err == "resource_not_found":
        return f"ok=false error=resource_not_found resource_id={res['resource_id']}"
    if err == "adapter_not_registered":
        return f"ok=false error=adapter_not_registered provider={res['provider'].value}"
    if err == "operation_not_supported":
        return f"ok=false error=operation_not_supported operation={res['operation']}"
    if err == "not_implemented":
        return f"ok=false error=not_implemented detail={res['detail']}"
    if err == "adapter_error":
        return f"ok=false error=adapter_error detail={res['detail']}"
    return f"exception=unexpected:{err}"


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    reg = R.ResourceRegistry()
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "reset":
                _conn.execute("DELETE FROM ecosystem_resources")
                _conn.commit()
                out.append("reset")
            elif op == "reg":
                # reg RID NAME PROVIDER TYPE ENV REPO DEPLOY REGION STATE OWNER TENANT CREATED UPDATED
                _, rid, name, prov, rtype, env, repo, dep, region, state, owner, tenant, created, updated = f
                try:
                    rec = R.ResourceRecord(
                        resource_id=rid, name=name, provider=parse_provider(prov), type=rtype,
                        environment=env, repository=opt(repo), deployment_id=opt(dep), region=opt(region),
                        state=parse_state(state), owner=owner, tenant_id=opt(tenant),
                        created_at=created, updated_at=updated,
                    )
                except KeyError:
                    out.append("err")
                    continue
                try:
                    reg.register(rec)
                    out.append("ok")
                except sqlite3.IntegrityError:
                    out.append("integrity_error")
            elif op == "get":
                r = reg.get(f[1])
                out.append("none" if r is None else "rec|" + fmt(r))
            elif op == "list":
                kw = {}
                for tok in f[1:]:
                    k, _, v = tok.partition("=")
                    if k == "provider":
                        kw["provider"] = parse_provider(v)
                    elif k == "state":
                        kw["state"] = parse_state(v)
                    elif k in ("environment", "owner", "tenant_id"):
                        kw[k] = v
                    elif k == "limit":
                        kw["limit"] = int(v)
                rows = reg.list(**kw)
                out.append("list=" + ",".join(r.resource_id for r in rows) if rows else "list=none")
            elif op == "state":
                _, rid, st, now = f
                CLOCK["now"] = now
                r = reg.update_state(rid, parse_state(st))
                out.append("none" if r is None else "rec|" + fmt(r))
            elif op == "link":
                _, rid, dep, now = f
                CLOCK["now"] = now
                r = reg.link_deployment(rid, dep)
                out.append("none" if r is None else "rec|" + fmt(r))
            elif op == "adapter":
                _, prov, kind = f
                reg.register_adapter(parse_provider(prov), adapter_path(kind))
                out.append("ok")
            elif op == "control":
                # control RID OP [key=value ...]   (payload keys are only commit_sha / deployment_id in the corpus)
                rid, opname = f[1], f[2]
                payload = {}
                for tok in f[3:]:
                    k, _, v = tok.partition("=")
                    payload[k] = v
                out.append(control_line(reg, rid, opname, payload))
            else:
                out.append("err")
        except KeyError:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

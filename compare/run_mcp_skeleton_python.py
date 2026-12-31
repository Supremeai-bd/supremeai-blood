#!/usr/bin/env python3
"""Reference side of the mcp_skeleton parity harness (upstream adaptive_engine/mcp_skeleton.py, unchanged).

The copy is reference/python/adaptive_engine/mcp_skeleton.py. Stubbed here (not under test in this slice):
- `adaptive_engine._store` (governance's SQLite helpers): a no-op connection, as in the governance driver.
- The registries the skeleton stores in `__init__` (resource, capability, health, deployment) and
  `adaptive_engine.correlation.current_correlation`: inert objects. This slice never calls their methods.
- `adaptive_engine.governance` is the real upstream module. ACT operations reach its `authorize` call with
  keyword arguments it does not accept (UB-016), so the TypeError is the real behaviour.
Script lines: see mcp_skeleton_harness.blood. One output line per op.
"""
import asyncio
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


class _Inert:
    pass


def _inert_getter(*a, **k):
    return _Inert()


class _Correlation:
    def as_headers(self):
        return {}


def _current_correlation():
    return _Correlation()


for mod_name, attrs in {
    "adaptive_engine.capability_registry": {"get_capability_registry": _inert_getter},
    "adaptive_engine.resource_registry": {"get_resource_registry": _inert_getter},
    "adaptive_engine.deployment_tracker": {"get_deployment_tracker": _inert_getter},
    "adaptive_engine.health_model": {"get_health_aggregator": _inert_getter},
    "adaptive_engine.correlation": {"current_correlation": _current_correlation},
}.items():
    m = types.ModuleType(mod_name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[mod_name] = m

from adaptive_engine import governance as _gov  # noqa: E402,F401  (upstream, unchanged)
from adaptive_engine import mcp_skeleton as S  # noqa: E402  (upstream, unchanged)


def parse_args(tokens):
    out = {}
    for t in tokens:
        k, _, v = t.partition("=")
        out[k] = v
    return out


def render(op: str, result) -> str:
    """Canonical one-line rendering of what `call` returned or raised."""
    if isinstance(result, BaseException):
        return f"exception={type(result).__name__} op={op}"
    if not result.get("ok"):
        return f"ok=false error={result['error']} operation={result.get('operation', op)}"
    r = result["result"]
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

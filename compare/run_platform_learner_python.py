#!/usr/bin/env python3
"""Reference side of the platform_learner parity harness (upstream adaptive_engine/platform_learner.py, unchanged
copy in reference/python/adaptive_engine/platform_learner.py).

The real `learn_from_docs` runs. Stubbed (the I/O and the model, not the logic under test):
- `httpx.AsyncClient`: `get` returns the scripted response (kind ok or status) or raises (kind error).
- `brain.model_router.ModelRouter`: `async_route_and_generate` returns the script's raw LLM text.
- `core.monitoring.logging_config.logger`: no-op.
- `tools.learning.agent_knowledge_store`: absent, so the save step hits its `except` branch (as in a light deploy).
- `datetime` in the learner and in the registry: a fake clock set by the `clock` op.
Output format: see platform_learner_harness.blood. The `fence` op patches `json.loads` inside the upstream module
(only to capture the text it receives), so the fence stripping is the upstream code, not a copy.
"""
import asyncio
import os
import sys
import types
from datetime import UTC, timedelta
from datetime import datetime as _RealDT
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

CLOCK = {"dt": _RealDT(1970, 1, 1, tzinfo=UTC)}


class _FakeDT(_RealDT):
    @classmethod
    def now(cls, tz=None):
        return CLOCK["dt"]


_fake_datetime_module = SimpleNamespace(datetime=_FakeDT, UTC=UTC)

# --- stubs --------------------------------------------------------------------------------------
SCRIPT = {"fetch": ("error", None), "llm": ""}
CAPTURED = []


class _Resp:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


class _AsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, follow_redirects=False):
        kind, value = SCRIPT["fetch"]
        if kind == "error":
            raise RuntimeError("unreachable")
        if kind == "ok":
            return _Resp(200, value)
        return _Resp(int(value), "ignored body")


_httpx = types.ModuleType("httpx")
_httpx.AsyncClient = _AsyncClient
sys.modules["httpx"] = _httpx


class _Router:
    async def async_route_and_generate(self, prompt, task_type="general", max_cost=0.0):
        CAPTURED.append(prompt)
        return {"text": SCRIPT["llm"]}


_brain = types.ModuleType("brain")
_brain_router = types.ModuleType("brain.model_router")
_brain_router.ModelRouter = _Router
_brain.model_router = _brain_router
sys.modules["brain"] = _brain
sys.modules["brain.model_router"] = _brain_router


class _Logger:
    def info(self, *a, **k):
        pass

    warning = error = debug = info


_core = types.ModuleType("core")
_core_mon = types.ModuleType("core.monitoring")
_core_log = types.ModuleType("core.monitoring.logging_config")
_core_log.logger = _Logger()
_core.monitoring = _core_mon
_core_mon.logging_config = _core_log
sys.modules["core"] = _core
sys.modules["core.monitoring"] = _core_mon
sys.modules["core.monitoring.logging_config"] = _core_log

from adaptive_engine import platform_learner as PL  # noqa: E402  (upstream, unchanged)
from adaptive_engine import registry as R  # noqa: E402  (upstream, unchanged)

PL.datetime = _fake_datetime_module
_REAL_JSON = PL.json
R.datetime = _fake_datetime_module

REG = {"r": R.PlatformRegistry()}


def profile_text(p):
    return "|".join([
        p.name,
        p.display_name,
        p.category,
        p.status,
        p.pricing_tier,
        p.learned_at.isoformat(),
        p.last_updated.isoformat(),
        repr(p.success_rate),
        ",".join(p.auth_methods) or "-",
        ",".join(p.capabilities) or "-",
        ",".join(p.deploy_methods) or "-",
        p.docs_url,
        escape(p.sdk_code),
    ])


def names_text():
    names = [p.name for p in REG["r"].list_platforms()]
    return "names=" + (",".join(names) if names else "-")


def escape(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n")


def unescape(s):
    out = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "n":
            out.append("\n")
            i += 2
        elif s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "\\":
            out.append("\\")
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


CAPTURED_JSON = []


def _capture_loads(text):
    """Stands in for `json.loads` inside upstream learn_from_docs: records the text it receives, returns {}."""
    CAPTURED_JSON.append(text)
    return {}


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
            REG["r"] = R.PlatformRegistry()
            out.append("new")
        elif op == "learn":
            kind, arg = f[3], f[4]
            SCRIPT["fetch"] = (kind, arg if kind != "error" else None) if kind != "status" else ("status", arg)
            SCRIPT["llm"] = f[5]
            CAPTURED.clear()
            learner = PL.PlatformLearner(_Router(), REG["r"])
            profile = asyncio.run(learner.learn_from_docs(f[1], f[2]))
            out.append(profile_text(profile) + "|" + names_text() + "|prompt=" + escape(CAPTURED[0]))
        elif op == "fence":
            # Only this op swaps json.loads, and it uses a throwaway registry so the shared one is unchanged.
            SCRIPT["fetch"] = ("ok", "body")
            SCRIPT["llm"] = unescape(f[1])
            CAPTURED_JSON.clear()
            PL.json = types.SimpleNamespace(loads=_capture_loads)
            try:
                learner = PL.PlatformLearner(_Router(), R.PlatformRegistry())
                asyncio.run(learner.learn_from_docs("fenceprobe", "https://docs.example.com"))
            finally:
                PL.json = _REAL_JSON
            out.append(escape(CAPTURED_JSON[0]))
        elif op == "list":
            out.append(names_text())
        else:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

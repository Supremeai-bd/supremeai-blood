#!/usr/bin/env python3
"""Reference Python runner for Phase 3.4 `core_limits_and_finops` parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg"


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def critical(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


def _load():
    for pkg in (
        "core", "core.monitoring", "core.utils", "core.limits",
        "core.finops", "core.rate_limiting", "core.middleware",
        "core.llm", "core.cache",
    ):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    env_mod = types.ModuleType("core.utils.environment")
    env_mod.supabase_url = lambda: ""
    sys.modules["core.utils.environment"] = env_mod

    cfg_mod = types.ModuleType("core.config")
    cfg_mod.settings = types.SimpleNamespace(redis_url=None)
    sys.modules["core.config"] = cfg_mod

    # Stub redis.asyncio
    redis_pkg = types.ModuleType("redis")
    redis_async = types.ModuleType("redis.asyncio")
    redis_pkg.asyncio = redis_async
    sys.modules["redis"] = redis_pkg
    sys.modules["redis.asyncio"] = redis_async

    state = {
        "rpm_allowed": True,
        "budget_allowed": True,
        "redis_available": True,
        "global_used": 0,
        "backend_error": False,
    }

    class _FakeARL:
        async def acquire(self, _k, limit=20, window=60):
            if state["backend_error"]:
                raise RuntimeError("limiter down")
            return state["rpm_allowed"]

    rl_mod = types.ModuleType("core.middleware.rate_limiter")
    rl_mod.AsyncRateLimiter = _FakeARL
    sys.modules["core.middleware.rate_limiter"] = rl_mod

    class _FakeBudget:
        async def check_user_budget(self, _uid, daily_limit=0):
            if state["backend_error"]:
                raise RuntimeError("budget down")
            return state["budget_allowed"]

    tb_mod = types.ModuleType("core.llm.token_budget")
    tb_mod.get_budget_manager = lambda: _FakeBudget()
    sys.modules["core.llm.token_budget"] = tb_mod

    class _FakeRedisClient:
        async def get(self, _k):
            if state["backend_error"]:
                raise RuntimeError("redis down")
            return str(state["global_used"])

    class _FakeRM:
        async def get_client_async(self):
            return _FakeRedisClient() if state["redis_available"] else None

    rm_mod = types.ModuleType("core.cache.redis_manager")
    rm_mod.redis_manager = _FakeRM()
    sys.modules["core.cache.redis_manager"] = rm_mod

    def _imp(name: str, path: Path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    win = _imp("core.rate_limiting.window", CP / "rate_limiting" / "window.py")
    sys.modules["core.rate_limiting"].DailyCounter = win.DailyCounter
    sys.modules["core.rate_limiting"].SlidingWindowHits = win.SlidingWindowHits
    rlq = _imp("core.limits.rate_limit_quota", CP / "limits" / "rate_limit_quota.py")
    fg = _imp("core.finops.guard", CP / "finops" / "guard.py")
    return win, rlq, fg, state


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    win, rlq, fg, state = _load()
    dc = win.DailyCounter(max_keys=50000)
    sw = win.SlidingWindowHits(window=60.0)
    env_keys = [
        "SUPREMEAI_TIER_DAILY_LIMIT_ANONYMOUS",
        "SUPREMEAI_TIER_DAILY_LIMIT_AUTHENTICATED",
        "SUPREMEAI_TIER_DAILY_LIMIT_PREMIUM",
        "SUPREMEAI_TIER_DAILY_LIMIT_ADMIN",
    ]
    out = []
    for raw in sys.stdin.read().splitlines():
        if not raw.strip():
            continue
        req = json.loads(raw)
        op = req["op"]

        if op == "daily_limits_from_env":
            saved = {k: os.environ.get(k) for k in env_keys}
            try:
                for k in env_keys:
                    os.environ.pop(k, None)
                for k, v in (req.get("env") or {}).items():
                    os.environ[k] = str(v)
                lim = rlq._daily_limits_from_env()
                tier = req.get("tier", "anonymous")
                picked = lim.get(tier, lim["anonymous"])
                out.append(_dump({
                    "admin": lim["admin"],
                    "anonymous": lim["anonymous"],
                    "authenticated": lim["authenticated"],
                    "picked": picked,
                    "premium": lim["premium"],
                }))
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

        elif op == "daily_counter_reset":
            dc = win.DailyCounter(max_keys=int(req.get("max_keys", 50000)))
            out.append('{"ok":true}')

        elif op == "daily_counter_hit":
            today = req.get("today", "2026-12-30")
            orig_strftime = win.time.strftime
            win.time.strftime = lambda _fmt, *_a: today
            try:
                ok = dc.hit(req.get("user_id", ""), int(req.get("limit", 10)))
            finally:
                win.time.strftime = orig_strftime
            out.append(_dump({"allowed": bool(ok), "size": len(dc._counts)}))

        elif op == "sw_reset":
            sw = win.SlidingWindowHits(window=float(req.get("window", 60.0)))
            sw._MAX_KEYS = int(req.get("max_keys", 1000))
            out.append('{"ok":true}')

        elif op == "sw_allow":
            now = float(req.get("now", 1000.0))
            orig_time = win.time.time
            win.time.time = lambda: now
            try:
                ok = sw.is_allowed(req.get("key", ""), limit=int(req.get("limit", 6)))
            finally:
                win.time.time = orig_time
            out.append(_dump({"allowed": bool(ok), "keys": len(sw._hits)}))

        elif op == "seconds_to_midnight":
            now = float(req.get("now", 0.0))
            orig_time = fg.time.time
            fg.time.time = lambda: now
            try:
                sec = fg._seconds_to_midnight_utc()
            finally:
                fg.time.time = orig_time
            out.append(_dump({"seconds": int(sec)}))

        elif op == "validate_settings":
            try:
                res = fg.validate_settings(req.get("payload") or {})
                out.append(_dump({"error": "", "ok": True, "out": res}))
            except ValueError as exc:
                out.append(_dump({"error": str(exc), "ok": False, "out": {}}))

        elif op == "merge_settings":
            m = fg._merge(req.get("row"))
            out.append(_dump({
                "enforce": bool(m["enforce"]),
                "global_daily_tokens": int(m["global_daily_tokens"]),
                "user_daily_tokens": int(m["user_daily_tokens"]),
                "user_rpm": int(m["user_rpm"]),
            }))

        elif op == "finops_check":
            now = float(req.get("now", 1000.0))
            state["rpm_allowed"] = bool(req.get("rpm_allowed", True))
            state["budget_allowed"] = bool(req.get("budget_allowed", True))
            state["redis_available"] = bool(req.get("redis_available", True))
            state["global_used"] = int(req.get("global_used", 0))
            state["backend_error"] = bool(req.get("backend_error", False))
            fg._cache["at"] = time.monotonic() + 3600.0
            fg._cache["value"] = fg._merge(req.get("settings"))
            orig_time = fg.time.time
            fg.time.time = lambda: now
            try:
                d = asyncio.run(fg.check(req.get("user_id", ""), {"role": req.get("role", "")}))
            finally:
                fg.time.time = orig_time
            out.append(_dump({
                "allowed": bool(d.allowed),
                "limit": int(d.limit),
                "message": fg.limit_message(d),
                "reason": d.reason,
                "retry_after": int(d.retry_after),
            }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

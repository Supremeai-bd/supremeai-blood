#!/usr/bin/env python3
"""Differential parity runner executing the 3 UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/cache.py
  - reference/python/gateway_pkg/service/ttl_cache.py
  - reference/python/gateway_pkg/service/image_cache.py

Stdlib-only (injects minimal `httpx` stub since L2 Redis network calls are not exercised).
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import pathlib
import sys
import threading
import types
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SVC_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service"

if "httpx" not in sys.modules:
    h = types.ModuleType("httpx")
    h.AsyncClient = object  # type: ignore[attr-defined]
    h.Timeout = object  # type: ignore[attr-defined]
    sys.modules["httpx"] = h


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SVC_DIR / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cache_mod = _load("cache_ref", "cache.py")
ttl_mod = _load("ttl_cache_ref", "ttl_cache.py")
img_mod = _load("image_cache_ref", "image_cache.py")

_REDIS_ENV_KEYS = [
    k
    for pair in cache_mod._UPSTASH_TIERS
    for k in pair
]


def _apply_redis_env(env: dict[str, str]) -> None:
    for k in _REDIS_ENV_KEYS:
        os.environ.pop(k, None)
    for k, v in env.items():
        os.environ[str(k)] = str(v)


async def _run_all() -> None:
    rc = cache_mod.MultiTierResponseCache(max_l1_size=1000, ttl_seconds=300)
    ts: dict[str, tuple[float, Any]] = {}
    tlock = threading.Lock()
    ic = img_mod.PromptImageCache(max_entries=64)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            print(json.dumps({"error": "bad_json"}, separators=(",", ":")))
            continue

        op = req.get("op", "")
        out: Any = {"error": "unknown_op"}

        if op == "rc_new":
            rc = cache_mod.MultiTierResponseCache(
                max_l1_size=int(req.get("max_l1_size", 1000)),
                ttl_seconds=int(req.get("ttl_seconds", 300)),
            )
            out = {"ok": True}
        elif op == "rc_is_cacheable":
            body = req.get("body")
            headers = req.get("headers")
            try:
                c = cache_mod.MultiTierResponseCache.is_cacheable(body, headers)
                out = {"cacheable": c}
            except ValueError:
                out = {"exc": "ValueError"}
            except TypeError:
                out = {"exc": "TypeError"}
        elif op == "rc_build_key":
            out = {"key": cache_mod.MultiTierResponseCache.build_key(req.get("body") or {})}
        elif op == "rc_set":
            _apply_redis_env({})
            now = float(req.get("now", 0.0))
            orig_t = cache_mod.time.time
            cache_mod.time.time = lambda: now  # type: ignore[assignment]
            try:
                ttl = req.get("ttl")
                await rc.set(
                    str(req.get("key", "")),
                    {"v": str(req.get("value", ""))},
                    ttl=None if ttl is None else int(ttl),
                )
            finally:
                cache_mod.time.time = orig_t
            out = {"keys": list(rc._l1.keys())}
        elif op == "rc_get":
            _apply_redis_env({})
            now = float(req.get("now", 0.0))
            orig_t = cache_mod.time.time
            cache_mod.time.time = lambda: now  # type: ignore[assignment]
            try:
                hit = await rc.get(str(req.get("key", "")))
            finally:
                cache_mod.time.time = orig_t
            out = {"value": None if hit is None else hit.get("v")}
        elif op == "rc_stats":
            _apply_redis_env(req.get("env") or {})
            st = rc.stats()
            out = {
                "l1_size": st["l1_size"],
                "l1_max_size": st["l1_max_size"],
                "hits": st["hits"],
                "misses": st["misses"],
                "hit_ratio": f"{st['hit_ratio']:.4f}",
                "redis_clusters_configured": st["redis_clusters_configured"],
            }
        elif op == "ttl_reset":
            ts.clear()
            out = {"ok": True}
        elif op == "ttl_put":
            now = float(req.get("now", 0.0))
            orig_t = ttl_mod.time.time
            ttl_mod.time.time = lambda: now  # type: ignore[assignment]
            try:
                ttl_mod.cache_put(
                    ts,
                    tlock,
                    int(req.get("max_entries", 4)),
                    str(req.get("key", "")),
                    str(req.get("value", "")),
                )
                out = {"ok": True, "keys": list(ts.keys())}
            except ValueError:
                out = {"exc": "ValueError"}
            finally:
                ttl_mod.time.time = orig_t
        elif op == "ttl_get":
            now = float(req.get("now", 0.0))
            orig_t = ttl_mod.time.time
            ttl_mod.time.time = lambda: now  # type: ignore[assignment]
            try:
                hit = ttl_mod.cache_get(ts, tlock, float(req.get("ttl_seconds", 60.0)), str(req.get("key", "")))
            finally:
                ttl_mod.time.time = orig_t
            out = {"value": hit}
        elif op == "img_enabled":
            out = {"enabled": img_mod.cache_enabled(req.get("env") or {})}
        elif op == "img_key":
            out = {
                "key": img_mod.cache_key(
                    str(req.get("prompt", "")),
                    str(req.get("model", "")),
                    int(req.get("count", 1)),
                )
            }
        elif op == "img_new":
            ic = img_mod.PromptImageCache(max_entries=int(req.get("max_entries", 64)))
            out = {"ok": True}
        elif op == "img_put":
            ic.put(str(req.get("key", "")), tuple(str(x) for x in (req.get("images") or [])))
            out = {"keys": list(ic._store.keys())}
        elif op == "img_get":
            hit = ic.get(str(req.get("key", "")))
            out = {"images": None if hit is None else list(hit)}
        elif op == "img_clear":
            ic.clear()
            out = {"ok": True}
        elif op == "img_stats":
            out = ic.stats()

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(_run_all())

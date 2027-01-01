#!/usr/bin/env python3
"""Reference Python runner for M41 chat_streaming_and_discovery parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_modules():
    for pkg in ("gateway", "gateway.service", "gateway.service.chat_completion", "gateway.service.providers"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    httpx_stub = types.ModuleType("httpx")
    httpx_stub.AsyncClient = object
    httpx_stub.HTTPError = Exception
    sys.modules["httpx"] = httpx_stub

    adapters_mod = types.ModuleType("gateway.service.providers.adapters")
    adapters_mod.PROVIDER_CONFIGS = {"openrouter": {"base_url": "https://openrouter.ai/api/v1"}}
    sys.modules["gateway.service.providers.adapters"] = adapters_mod

    for name, rel, pkg in (
        ("gateway.service.providers.web_engines", "service/providers/web_engines.py", "gateway.service.providers"),
        ("gateway.service.free_route_policy", "service/free_route_policy.py", "gateway.service"),
        ("gateway.service.source_discovery_chat", "service/source_discovery_chat.py", "gateway.service"),
        ("gateway.service.chat_completion.streaming", "service/chat_completion/streaming.py", "gateway.service.chat_completion"),
        ("gateway.service.free_model_discovery", "service/free_model_discovery.py", "gateway.service"),
    ):
        spec = importlib.util.spec_from_file_location(name, GW / rel)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = pkg
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return (
        sys.modules["gateway.service.source_discovery_chat"],
        sys.modules["gateway.service.chat_completion.streaming"],
        sys.modules["gateway.service.free_model_discovery"],
    )


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _sim_stream_python(st_mod, req: dict) -> dict:
    """Run the unmodified `_aiter_stream_first_token` with a deterministic virtual clock."""
    entered = float(req.get("entered", 0.0))
    now_box = [entered]
    orig_monotonic = st_mod.time.monotonic
    orig_wait_for = st_mod.asyncio.wait_for

    def fake_monotonic():
        return now_box[0]

    async def fake_wait_for(coro, timeout):
        # Peek arrival time via coroutine
        item, arrive_t = await coro
        if arrive_t - now_box[0] > timeout:
            raise asyncio.TimeoutError()
        now_box[0] = arrive_t
        return item

    events = req.get("events", [])

    class ScriptedIter:
        def __init__(self):
            self.i = 0

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self.i >= len(events):
                raise StopAsyncIteration()
            ev = events[self.i]
            idx = self.i
            self.i += 1
            data = {"idx": idx}
            if ev.get("has_delta"):
                data["delta"] = "x"
            if ev.get("has_tool_calls"):
                data["tool_calls"] = [{"id": "c1"}]
            item = (ev.get("kind", ""), data)
            # When committed, _aiter_stream_first_token awaits __anext__ directly (not via wait_for)
            if self._committed_flag[0]:
                now_box[0] = float(ev.get("t", now_box[0]))
                return item
            return (item, float(ev.get("t", now_box[0])))

    st_mod.time.monotonic = fake_monotonic
    st_mod.asyncio.wait_for = fake_wait_for
    yielded_kinds = []
    yielded_indices = []
    committed_flag = [False]
    timed_out = False

    async def run():
        nonlocal timed_out
        it = ScriptedIter()
        it._committed_flag = committed_flag
        try:
            async for kind, data in st_mod._aiter_stream_first_token(
                it,
                connect_timeout_s=float(req.get("connect_timeout_s", 5.0)),
                first_token_timeout_s=float(req.get("first_token_timeout_s", 8.0)),
                route_deadline=req.get("route_deadline"),
                heartbeat_ceiling_s=req.get("heartbeat_ceiling_s"),
            ):
                if kind == "event" and (data.get("delta") or data.get("tool_calls")):
                    committed_flag[0] = True
                yielded_kinds.append(kind)
                yielded_indices.append(data["idx"])
        except asyncio.TimeoutError:
            timed_out = True

    try:
        asyncio.run(run())
    finally:
        st_mod.time.monotonic = orig_monotonic
        st_mod.asyncio.wait_for = orig_wait_for

    return {
        "yielded_kinds": yielded_kinds,
        "yielded_indices": yielded_indices,
        "committed": committed_flag[0],
        "timed_out": timed_out,
    }


def main() -> None:
    sdc, st, fmd = _load_modules()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "safe_title":
            print(_dumps({"title": sdc._safe_title(req.get("value"))}))
            continue

        if op == "safe_link":
            print(_dumps({"link": sdc._safe_link(req.get("value"))}))
            continue

        if op == "is_bengali_request":
            print(_dumps({"bengali": sdc.is_bengali_request(req.get("text"), req.get("pref"))}))
            continue

        if op == "render_discovery":
            try:
                t = sdc.render_discovery(req.get("payload"), bengali=bool(req.get("bengali", False)))
                print(_dumps({"ok": True, "text": t, "error": ""}))
            except ValueError as exc:
                print(_dumps({"ok": False, "text": "", "error": str(exc)}))
            continue

        if op == "safe_stream_error":
            print(_dumps({"message": st._safe_stream_error(req.get("raw", ""))}))
            continue

        if op == "simulate_first_token":
            print(_dumps(_sim_stream_python(st, req)))
            continue

        if op == "extract_free_model":
            print(_dumps({"model": fmd._extract_free_aggregator_model(req.get("item"))}))
            continue

        if op == "filter_free_catalog":
            listings = req.get("listings", [])
            route_models = req.get("route_models", [])
            free = {fmd._extract_free_aggregator_model(item) for item in listings}
            free.difference_update(
                item["id"] for item in listings
                if isinstance(item, dict) and isinstance(item.get("id"), str) and fmd._extract_free_aggregator_model(item) is None
            )
            print(_dumps({"models": [m for m in route_models if m in free]}))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

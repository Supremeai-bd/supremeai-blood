#!/usr/bin/env python3
"""Reference Python runner for M46 provider_adapters parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import sys
import time
import types
from pathlib import Path

logging.disable(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_modules():
    for pkg in ("gateway", "gateway.service", "gateway.service.providers"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    httpx_stub = types.ModuleType("httpx")
    httpx_stub.AsyncClient = object
    httpx_stub.Timeout = object
    httpx_stub.Limits = object
    sys.modules["httpx"] = httpx_stub

    mr_stub = types.ModuleType("gateway.model_registry")
    mr_stub.resolve_model_from_env = lambda env_key, prov: "default-model"
    sys.modules["gateway.model_registry"] = mr_stub

    for name, rel, pkg in (
        ("gateway.service.providers.web_engines", "service/providers/web_engines.py", "gateway.service.providers"),
        ("gateway.service.free_route_policy", "service/free_route_policy.py", "gateway.service"),
        ("gateway.service.relay_health", "service/relay_health.py", "gateway.service"),
        ("gateway.service.response_guard", "response_guard.py", "gateway.service"),
        ("gateway.service.providers.adapters", "service/providers/adapters.py", "gateway.service.providers"),
    ):
        spec = importlib.util.spec_from_file_location(name, (GW / rel).resolve())
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = pkg
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return (
        sys.modules["gateway.service.providers.adapters"],
        sys.modules["gateway.service.free_route_policy"],
    )


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main() -> None:
    os.environ.clear()
    now_utc = [1700000000.0]
    now_mono = [100.0]
    time.time = lambda: now_utc[0]
    time.monotonic = lambda: now_mono[0]

    ad, frp = _load_modules()

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "completion_text":
            print(_dumps({"text": ad._completion_text(req.get("data"))}))
            continue

        if op == "openrouter_headers":
            os.environ["OPENROUTER_REFERER"] = req.get("openrouter_referer", "")
            os.environ["RENDER_EXTERNAL_URL"] = req.get("render_url", "")
            ad._default_referer = lambda: req.get("default_referer", "")
            hdrs = {"Content-Type": "application/json"}
            ad._apply_openrouter_headers(hdrs, req.get("provider", ""))
            print(_dumps(hdrs))
            continue

        if op == "mask_host":
            print(_dumps({"masked": ad._mask_host(req.get("url", ""))}))
            continue

        if op == "normalize_stealth_url":
            print(_dumps({"url": ad.normalize_stealth_url(req.get("url", ""))}))
            continue

        if op == "has_image_input":
            print(_dumps({"has_image": ad.has_image_input(req.get("payload", {}))}))
            continue

        if op == "provider_payload":
            print(_dumps(ad._provider_payload(req.get("payload", {}), req.get("provider", ""), stream=bool(req.get("stream", False)))))
            continue

        if op == "cascade_deadline_s":
            os.environ["CHAT_CASCADE_DEADLINE_S"] = req.get("env_raw", "")
            d = ad._cascade_deadline_s(req.get("explicit"))
            print(_dumps({"deadline_s": f"{d:.2f}"}))
            continue

        if op == "resolve_candidate_models":
            now_utc[0] = float(req.get("now_utc", 1700000000.0))
            now_mono[0] = float(req.get("now_mono", 100.0))
            os.environ["SUPREMEAI_FREE_ROUTE_POLICY"] = req.get("policy_raw", "")
            os.environ["SUPREMEAI_FREE_ROUTE_HMAC_KEY"] = req.get("salt", "")
            frp._policy.cache_clear()
            prov = req["provider"]
            base = req["base_url"]
            key = req["api_key"]
            ad.PROVIDER_CONFIGS[prov] = {"base_url": base, "default_model": "d"}
            ad._PAID_MODELS.clear()
            for pm in req.get("paid_models", []):
                ad._PAID_MODELS.add((pm["provider"], pm["model"]))
            sraw = req.get("slot")
            if sraw is None:
                slot = None
            else:
                cid = frp.credential_identity(prov, base, key) if sraw.get("match_identity") else None
                slot = types.SimpleNamespace(
                    catalog_identity=cid,
                    catalog_valid_until=float(sraw.get("catalog_valid_until", 0.0)),
                    discovered_models=list(sraw.get("discovered_models", [])),
                    unsupported_models=set(sraw.get("unsupported_models", [])),
                    preferred_model=sraw.get("preferred_model"),
                )
            cands = ad._resolve_candidate_models(
                prov, key, slot, req.get("client_model", "auto"), vision=bool(req.get("vision", False))
            )
            print(_dumps(cands))
            continue

        if op == "classify_cascade_step":
            sc = int(req.get("status_code", 200))
            data = req.get("data", {})
            if 200 <= sc < 300:
                if ad.is_degenerate_repetition(ad._completion_text(data)):
                    out = {"action": "cascade", "effective_status": 502, "mark_paid": False, "mark_unsupported": False, "zero_remaining_free": False}
                else:
                    out = {"action": "return_ok", "effective_status": sc, "mark_paid": False, "mark_unsupported": False, "zero_remaining_free": False}
            elif sc == 402:
                out = {"action": "cascade", "effective_status": 402, "mark_paid": True, "mark_unsupported": True, "zero_remaining_free": False}
            elif sc in (404, 400, 429, 503):
                out = {"action": "cascade", "effective_status": sc, "mark_paid": False, "mark_unsupported": sc in (404, 400), "zero_remaining_free": sc == 429}
            else:
                out = {"action": "stop_error", "effective_status": sc, "mark_paid": False, "mark_unsupported": False, "zero_remaining_free": False}
            print(_dumps(out))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

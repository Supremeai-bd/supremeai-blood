#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/service/providers/web_engines.py
  - reference/python/gateway_pkg/service/web_engine_health.py

Stdlib-only (injects a minimal `httpx` stub since only pure parsing/seeding/state
functions are exercised — no network calls). Reads JSON-lines from stdin, emits
compact JSON-lines to stdout.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import math
import pathlib
import sys
import types
from typing import Any

logging.disable(logging.CRITICAL)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SVC_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service"


def _load_modules():
    if "httpx" not in sys.modules:
        httpx_stub = types.ModuleType("httpx")
        httpx_stub.HTTPError = Exception  # type: ignore[attr-defined]
        sys.modules["httpx"] = httpx_stub

    pkg = types.ModuleType("_weh_pkg")
    pkg.__path__ = [str(SVC_DIR)]  # type: ignore[attr-defined]
    sys.modules["_weh_pkg"] = pkg

    prov_pkg = types.ModuleType("_weh_pkg.providers")
    prov_pkg.__path__ = [str(SVC_DIR / "providers")]  # type: ignore[attr-defined]
    sys.modules["_weh_pkg.providers"] = prov_pkg

    we_spec = importlib.util.spec_from_file_location(
        "_weh_pkg.providers.web_engines", SVC_DIR / "providers" / "web_engines.py"
    )
    assert we_spec and we_spec.loader
    we_mod = importlib.util.module_from_spec(we_spec)
    sys.modules["_weh_pkg.providers.web_engines"] = we_mod
    we_spec.loader.exec_module(we_mod)

    weh_spec = importlib.util.spec_from_file_location(
        "_weh_pkg.web_engine_health", SVC_DIR / "web_engine_health.py"
    )
    assert weh_spec and weh_spec.loader
    weh_mod = importlib.util.module_from_spec(weh_spec)
    sys.modules["_weh_pkg.web_engine_health"] = weh_mod
    weh_spec.loader.exec_module(weh_mod)
    return weh_mod


weh = _load_modules()


class _Slot:
    def __init__(self, provider: str, name: str, ewma_latency_ms: float = 0.0, cooldown_until: float = 0.0) -> None:
        self.provider = provider
        self.name = name
        self.ewma_latency_ms = float(ewma_latency_ms)
        self.cooldown_until = float(cooldown_until)


class _Pool:
    def __init__(self, provider: str, slots: list[_Slot], sink: list[dict[str, Any]], clock_box: list[float]) -> None:
        self.provider = provider
        self.slots = slots
        self._sink = sink
        self._clock_box = clock_box

    def report_injury(self, slot: _Slot, status: int, *, ceiling_s: float) -> None:
        slot.cooldown_until = self._clock_box[0] + float(ceiling_s)
        self._sink.append(
            {
                "provider": self.provider,
                "slot": slot.name,
                "status": int(status),
                "ceiling_s": f"{float(ceiling_s):.1f}",
            }
        )


class _Squad:
    def __init__(self, slots: list[_Slot], sink: list[dict[str, Any]], clock_box: list[float]) -> None:
        self.slots = slots
        self.pools: dict[str, _Pool] = {}
        by_prov: dict[str, list[_Slot]] = {}
        for s in slots:
            by_prov.setdefault(s.provider, []).append(s)
        for prov, sl in by_prov.items():
            self.pools[prov] = _Pool(prov, sl, sink, clock_box)


def _fmt_lat(v: float) -> str:
    if math.isinf(v):
        return "inf"
    return f"{v:.1f}"


def main() -> None:
    slots: list[_Slot] = []
    injuries: list[dict[str, Any]] = []
    clock_box = [0.0]
    squad = _Squad(slots, injuries, clock_box)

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
        if op == "reset":
            weh.reset_disabled_parks()
            slots = [
                _Slot(
                    str(s.get("provider", "")),
                    str(s.get("name", "")),
                    float(s.get("ewma_latency_ms", 0.0)),
                    float(s.get("cooldown_until", 0.0)),
                )
                for s in (req.get("slots") or [])
                if isinstance(s, dict)
            ]
            injuries = []
            squad = _Squad(slots, injuries, clock_box)
            out: Any = {"ok": True}
        elif op == "set_cooldown":
            prov = str(req.get("provider", ""))
            name = str(req.get("name", ""))
            cd = float(req.get("cooldown_until", 0.0))
            for s in slots:
                if s.provider == prov and s.name == name:
                    s.cooldown_until = cd
            out = {"ok": True}
        elif op == "engine_providers":
            out = {k: list(v) for k, v in weh.engine_providers().items()}
        elif op == "parse_latency":
            lats = weh.parse_engine_latency(req.get("doc"))
            out = {k: _fmt_lat(v) for k, v in lats.items()}
        elif op == "seed_latency":
            has_squad = bool(req.get("has_squad", True))
            raw_lats = req.get("latencies") or {}
            lats = {str(k): float(v) for k, v in raw_lats.items()}
            seeded = weh.seed_latency(squad if has_squad else None, lats)
            out = {
                "seeded": seeded,
                "slots": [
                    {
                        "provider": s.provider,
                        "name": s.name,
                        "ewma_latency_ms": _fmt_lat(s.ewma_latency_ms),
                    }
                    for s in slots
                ],
            }
        elif op == "parse_sessions":
            out = weh.parse_session_states(req.get("doc"))
        elif op == "apply_sessions":
            has_squad = bool(req.get("has_squad", True))
            sts = {str(k): str(v) for k, v in (req.get("states") or {}).items()}
            now = float(req.get("now", 0.0))
            clock_box[0] = now
            injuries.clear()
            cooled = weh.apply_session_states(squad if has_squad else None, sts, now=now)
            out = {
                "cooled": cooled,
                "injuries": list(injuries),
                "parked": [[p, n] for p, n in weh.parked_slots()],
                "slots": [
                    {
                        "provider": s.provider,
                        "name": s.name,
                        "cooldown_until": f"{s.cooldown_until:.1f}",
                    }
                    for s in slots
                ],
            }
        else:
            out = {"error": "unknown_op"}

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

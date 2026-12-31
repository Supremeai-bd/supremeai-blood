"""Python reference runner for `reference/python/gateway_pkg/service/route_arbiter.py`."""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SVC_DIR = ROOT / "reference" / "python" / "gateway_pkg" / "service"


@dataclass
class _StubKeySlot:
    provider: str
    name: str
    rank_latency_ms: float = 0.0
    remaining_free: int | None = None
    free_limit: int | None = None
    consecutive_failures: int = 0
    vision_ok: bool = True


class _StubFederationSquad:
    def __init__(self, slots: list[_StubKeySlot]) -> None:
        self._slots = slots

    def get_candidate_slots(self, provider: str, vision: bool = False) -> list[tuple[str, _StubKeySlot]]:
        out: list[tuple[str, _StubKeySlot]] = []
        is_auto = provider == "auto"
        for s in self._slots:
            if not is_auto and s.provider != provider:
                continue
            if vision and not s.vision_ok:
                continue
            out.append((s.provider, s))
        return out


# Wire package hierarchy so relative imports in `route_arbiter.py` resolve to our vendored copies.
pkg = types.ModuleType("gateway_ra_pkg")
pkg.__path__ = [str(SVC_DIR)]  # type: ignore[attr-defined]
prov_pkg = types.ModuleType("gateway_ra_pkg.providers")
prov_pkg.__path__ = [str(SVC_DIR / "providers")]  # type: ignore[attr-defined]
pool_mod = types.ModuleType("gateway_ra_pkg.pool")
pool_mod.FederationSquad = _StubFederationSquad  # type: ignore[attr-defined]
pool_mod.KeySlot = _StubKeySlot  # type: ignore[attr-defined]

sys.modules["gateway_ra_pkg"] = pkg
sys.modules["gateway_ra_pkg.providers"] = prov_pkg
sys.modules["gateway_ra_pkg.pool"] = pool_mod

for mod_name, path in [
    ("gateway_ra_pkg.providers.web_engines", SVC_DIR / "providers" / "web_engines.py"),
    ("gateway_ra_pkg.adaptive_routing", SVC_DIR / "adaptive_routing.py"),
    ("gateway_ra_pkg.free_route_policy", SVC_DIR / "free_route_policy.py"),
    ("gateway_ra_pkg.route_arbiter", SVC_DIR / "route_arbiter.py"),
]:
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    assert spec is not None and spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = m
    spec.loader.exec_module(m)

ra = sys.modules["gateway_ra_pkg.route_arbiter"]


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    if req.get("op") != "choose_best_route":
        return {"error": "unknown_op"}
    has_squad = bool(req.get("has_squad", True))
    slots = [
        _StubKeySlot(
            provider=str(s.get("provider", "")),
            name=str(s.get("name", "")),
            rank_latency_ms=float(s.get("rank_latency_ms", 0.0)),
            remaining_free=s.get("remaining_free"),
            free_limit=s.get("free_limit"),
            consecutive_failures=int(s.get("consecutive_failures", 0)),
            vision_ok=bool(s.get("vision_ok", True)),
        )
        for s in (req.get("slots") or [])
    ]
    arbiter = ra.DynamicRouteArbiter(squad=_StubFederationSquad(slots) if has_squad else None)
    d = arbiter.choose_best_route(
        requested_model=str(req.get("requested_model", "")),
        preferred_provider=req.get("preferred_provider"),
        adaptive_routes={},
        stealth_available=bool(req.get("stealth_available", False)),
        has_image=bool(req.get("has_image", False)),
    )
    return {
        "route_type": d.route_type,
        "target_latency_ms": f"{d.target_latency_ms:.1f}",
        "allow_stealth_fallback": bool(d.allow_stealth_fallback),
        "candidates": [f"{p}:{s.name}" for p, s in (d.candidate_slots or [])],
    }


def main() -> None:
    out: list[str] = []
    for raw in sys.stdin:
        line = raw.rstrip("\r\n")
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            out.append('{"error":"bad_json"}')
            continue
        out.append(json.dumps(_dispatch(req), separators=(",", ":"), ensure_ascii=False))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))


if __name__ == "__main__":
    main()

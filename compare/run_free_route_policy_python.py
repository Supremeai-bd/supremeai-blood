"""Python reference runner for `reference/python/gateway_pkg/service/free_route_policy.py`."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SVC_DIR = ROOT / "reference" / "python" / "gateway_pkg" / "service"

# Wire package hierarchy so `from .providers.web_engines import WEB_ENGINES_BY_PROVIDER` loads unmodified.
pkg = types.ModuleType("gateway_frp_pkg")
pkg.__path__ = [str(SVC_DIR)]  # type: ignore[attr-defined]
prov_pkg = types.ModuleType("gateway_frp_pkg.providers")
prov_pkg.__path__ = [str(SVC_DIR / "providers")]  # type: ignore[attr-defined]
sys.modules["gateway_frp_pkg"] = pkg
sys.modules["gateway_frp_pkg.providers"] = prov_pkg

we_spec = importlib.util.spec_from_file_location(
    "gateway_frp_pkg.providers.web_engines", str(SVC_DIR / "providers" / "web_engines.py")
)
assert we_spec is not None and we_spec.loader is not None
we_mod = importlib.util.module_from_spec(we_spec)
sys.modules[we_spec.name] = we_mod
we_spec.loader.exec_module(we_mod)

frp_spec = importlib.util.spec_from_file_location(
    "gateway_frp_pkg.free_route_policy", str(SVC_DIR / "free_route_policy.py")
)
assert frp_spec is not None and frp_spec.loader is not None
frp = importlib.util.module_from_spec(frp_spec)
sys.modules[frp_spec.name] = frp
frp_spec.loader.exec_module(frp)


def _dispatch(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")

    if op == "https_base":
        try:
            return {"base": frp._https_base(str(req.get("url", "")))}
        except ValueError:
            return {"base": None}

    if op == "credential_identity":
        os.environ[frp.HMAC_KEY_ENV] = str(req.get("hmac_key_hex", ""))
        ident = frp.credential_identity(
            str(req.get("provider", "")),
            str(req.get("base_url", "")),
            str(req.get("api_key", "")),
        )
        if ident is None:
            return {"ok": False}
        return {"ok": True, "provider": ident[0], "base_url": ident[1], "tag": ident[2]}

    if op == "count_policy_entries":
        frp._policy.cache_clear()
        return {"count": len(frp._policy(str(req.get("raw_policy", ""))))}

    if op == "approved_route":
        os.environ[frp.POLICY_ENV] = str(req.get("raw_policy", ""))
        os.environ[frp.HMAC_KEY_ENV] = str(req.get("hmac_key_hex", ""))
        frp._policy.cache_clear()
        now = float(req.get("now_epoch", 1700000000.0))
        saved_time = frp.time.time
        try:
            frp.time.time = lambda: now
            res = frp.approved_route(
                str(req.get("provider", "")),
                str(req.get("base_url", "")),
                str(req.get("api_key", "")),
                vision=bool(req.get("vision", False)),
            )
        finally:
            frp.time.time = saved_time
        if res is None:
            return {"approved": False}
        return {
            "approved": True,
            "provider": res.identity[0],
            "base_url": res.identity[1],
            "tag": res.identity[2],
            "models": list(res.models),
            "evidence_engine": res.evidence.engine if res.evidence is not None else None,
        }

    return {"error": "unknown_op"}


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

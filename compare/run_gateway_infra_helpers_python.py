#!/usr/bin/env python3
"""Python reference runner for M50 `gateway_infra_helpers` parity."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import re
import sys
import types
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SVC_DIR = ROOT / "reference" / "python" / "gateway_pkg" / "service"


def _load_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _install_modules():
    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = ""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class APIRouter:
        def __init__(self, *a, **kw):
            pass
        def get(self, *a, **kw):
            return lambda fn: fn
        def post(self, *a, **kw):
            return lambda fn: fn
        def put(self, *a, **kw):
            return lambda fn: fn

    class Request:
        def __init__(self, headers=None, query_params=None, raw_body=""):
            self.headers = headers or {}
            self.query_params = query_params or {}
            self._raw_body = raw_body
        async def json(self):
            return json.loads(self._raw_body)

    fa = types.ModuleType("fastapi")
    fa.APIRouter = APIRouter
    fa.HTTPException = HTTPException
    fa.Request = Request
    fa_resp = types.ModuleType("fastapi.responses")
    fa_resp.Response = object
    fa_resp.StreamingResponse = object
    sys.modules["fastapi"] = fa
    sys.modules["fastapi.responses"] = fa_resp

    # Stub httpx
    hx = types.ModuleType("httpx")
    class HTTPError(Exception):
        pass
    hx.HTTPError = HTTPError
    sys.modules["httpx"] = hx

    # Minimal pydantic shim (in case CI python lacks pydantic, OR use real pydantic if installed)
    has_pydantic = False
    try:
        import pydantic  # noqa: F401
        has_pydantic = True
    except ImportError:
        pd = types.ModuleType("pydantic")
        class ValidationError(Exception):
            pass
        class BaseModel:
            model_fields: dict = {}
            def __init__(self, **kw):
                for k, v in kw.items():
                    setattr(self, k, v)
        pd.BaseModel = BaseModel
        pd.ConfigDict = lambda **kw: kw
        pd.Field = lambda *a, **kw: None
        pd.ValidationError = ValidationError
        sys.modules["pydantic"] = pd

    # Wire gateway + gateway.config + gateway.rate_limit + gateway.service
    gw = types.ModuleType("gateway")
    gw.__path__ = [str(SVC_DIR.parent)]
    svc = types.ModuleType("gateway.service")
    svc.__path__ = [str(SVC_DIR)]
    sys.modules["gateway"] = gw
    sys.modules["gateway.service"] = svc

    cfg = types.ModuleType("gateway.config")
    cfg.utc_ts = lambda: 0
    sys.modules["gateway.config"] = cfg

    @dataclass
    class RateDecision:
        allowed: bool
        remaining: int
        reset_epoch: int
        retry_after_s: int | None = None

    class SlidingWindowLimiter:
        def __init__(self, window_s, max_requests, max_keys=10000, clock=None):
            self.window_s = window_s
            self.max_requests = max_requests
        async def check(self, key):
            return RateDecision(True, self.max_requests - 1, 0, None)

    rl_base = types.ModuleType("gateway.rate_limit")
    rl_base.RateDecision = RateDecision
    rl_base.SlidingWindowLimiter = SlidingWindowLimiter
    sys.modules["gateway.rate_limit"] = rl_base

    ss = types.ModuleType("gateway.service.supabase_settings")
    ss.supabase_url = lambda: (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    ss.supabase_service_key = lambda: (os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    sys.modules["gateway.service.supabase_settings"] = ss

    # Minimal auth_identity stub for sync_hub
    ai = types.ModuleType("gateway.service.auth_identity")
    ai.extract_token = lambda req: ""
    ai.resolve_user_id_from_token = lambda tok, require_registered=True: tok
    sys.modules["gateway.service.auth_identity"] = ai

    rrl = _load_file("gateway.service.redis_rate_limit", SVC_DIR / "redis_rate_limit.py")
    reg = _load_file("gateway.service.registry_lookup", SVC_DIR / "registry_lookup.py")
    seam_mod = _load_file("gateway.service.route_seam", SVC_DIR / "route_seam.py")
    sh = _load_file("gateway.service.sync_hub", SVC_DIR / "sync_hub.py")
    sd = _load_file("gateway.service.studio_data", SVC_DIR / "studio_data.py")

    # Also register gateway.service.app for route_seam.seam()
    app_mod = types.ModuleType("gateway.service.app")
    app_mod._verify_client_auth = lambda req, k: False
    sys.modules["gateway.service.app"] = app_mod

    return HTTPException, Request, has_pydantic, app_mod, rrl, reg, seam_mod, sh, sd


class _FakePipe:
    def __init__(self, store: dict[str, int]):
        self._store = store
        self._key = ""
        self._exp = 0
    def incr(self, key: str):
        self._key = key
    def expire(self, key: str, sec: int):
        self._exp = sec
    async def execute(self):
        self._store[self._key] = self._store.get(self._key, 0) + 1
        return self._store[self._key], True


class _FakeRedis:
    def __init__(self, store: dict[str, int]):
        self._store = store
        self.last_pipe: _FakePipe | None = None
    def pipeline(self):
        self.last_pipe = _FakePipe(self._store)
        return self.last_pipe


def _validate_customer_stdlib(payload: dict) -> dict:
    """Exact mirror of studio_data.CustomerFields when pydantic isn't installed."""
    allowed = {
        "name", "email", "tier", "status", "mrr", "tokensUsed", "tokenLimit",
        "connectedRepos", "githubHandle", "region", "isDeveloperEligible",
    }
    if not isinstance(payload, dict) or any(k not in allowed for k in payload):
        return {"ok": False}
    name = payload.get("name")
    email = payload.get("email")
    if not isinstance(name, str) or not isinstance(email, str):
        return {"ok": False}
    name = name.strip()
    email = email.strip()
    if not (1 <= len(name) <= 255) or len(email) > 255 or not re.match(r"^\S+@\S+\.\S+$", email):
        return {"ok": False}
    tier = payload.get("tier", "Free")
    if not isinstance(tier, str) or tier.strip() not in ("Free", "Pro", "Enterprise"):
        return {"ok": False}
    tier = tier.strip()
    status = payload.get("status", "active")
    if not isinstance(status, str) or status.strip() not in ("active", "past_due", "suspended"):
        return {"ok": False}
    status = status.strip()
    mrr = payload.get("mrr", 0)
    if isinstance(mrr, bool) or not isinstance(mrr, (int, float)) or mrr < 0:
        return {"ok": False}
    tu = payload.get("tokensUsed", 0)
    tl = payload.get("tokenLimit", 100000)
    cr = payload.get("connectedRepos", 0)
    for x in (tu, tl, cr):
        if isinstance(x, bool) or not isinstance(x, int) or x < 0:
            return {"ok": False}
    dev = payload.get("isDeveloperEligible", False)
    if not isinstance(dev, bool):
        return {"ok": False}
    return {
        "ok": True, "name": name, "email": email, "tier": tier, "status": status,
        "mrr": f"{float(mrr):.2f}", "tokensUsed": tu, "tokenLimit": tl,
        "connectedRepos": cr, "isDeveloperEligible": dev,
    }


def _apply_platform_stdlib(mode: str, patch: dict, has_revision: bool) -> dict:
    """Exact mirror of studio_data.change_platform validation when pydantic isn't installed."""
    cfg = {
        "maintenanceMode": False,
        "maintenanceMessage": "",
        "announcementBanner": {"active": False, "message": "hello", "level": "info"},
        "allowNewSignups": True,
        "defaultModelId": "m1",
        "featureFlags": {"maintenance_mode": False, "beta_ui": False},
        "modelPolicies": {
            "m1": {"enabled": True, "minTier": "Free"},
            "m2": {"enabled": True, "minTier": "Pro"},
        },
    }
    if mode == "settings":
        p = {k: v for k, v in patch.items() if k != "actor"}
        allowed = {"maintenanceMode", "maintenanceMessage", "announcementBanner", "allowNewSignups", "defaultModelId"}
        if not p or set(p) - allowed:
            return {"ok": False, "status": 422, "detail": "Invalid platform settings update."}
        if "defaultModelId" in p and (not isinstance(p["defaultModelId"], str) or p["defaultModelId"] not in cfg["modelPolicies"]):
            return {"ok": False, "status": 422, "detail": "Unknown default model."}
        if isinstance(p.get("announcementBanner"), dict):
            p["announcementBanner"] = {**cfg["announcementBanner"], **p["announcementBanner"]}
        cfg.update(p)
        cfg["featureFlags"]["maintenance_mode"] = cfg["maintenanceMode"]
    elif mode == "flag":
        name = patch.get("name")
        if not isinstance(name, str) or name not in cfg["featureFlags"] or not isinstance(patch.get("enabled"), bool):
            return {"ok": False, "status": 422, "detail": "Unknown flag or invalid enabled value."}
        cfg["featureFlags"][name] = patch["enabled"]
        if name == "maintenance_mode":
            cfg["maintenanceMode"] = patch["enabled"]
    elif mode == "policy":
        model = patch.get("modelId")
        if not isinstance(model, str) or model not in cfg["modelPolicies"] or not ({"enabled", "minTier"} & patch.keys()):
            return {"ok": False, "status": 422, "detail": "Unknown model or missing policy."}
        cfg["modelPolicies"][model].update({k: patch[k] for k in ("enabled", "minTier") if k in patch})
    if not has_revision:
        return {"ok": False, "status": 503, "detail": "Studio settings lack a revision timestamp."}
    return {
        "ok": True, "status": 200,
        "maintenanceMode": cfg["maintenanceMode"],
        "defaultModelId": cfg["defaultModelId"],
        "banner_active": cfg["announcementBanner"]["active"],
        "banner_level": cfg["announcementBanner"]["level"],
        "policy_m1_enabled": cfg["modelPolicies"]["m1"]["enabled"],
        "policy_m1_tier": cfg["modelPolicies"]["m1"]["minTier"],
        "flag_maintenance_mode": cfg["featureFlags"]["maintenance_mode"],
        "flag_beta_ui": cfg["featureFlags"]["beta_ui"],
    }


async def _run() -> None:
    HTTPException, Request, has_pydantic, app_mod, rrl, reg, seam_mod, sh, sd = _install_modules()
    now_clock = [100.0]
    rrl.time = types.SimpleNamespace(time=lambda: now_clock[0])
    sh.time = types.SimpleNamespace(time=lambda: now_clock[0])
    rl_store: dict[str, int] = {}

    # Patch sync_hub remote persistence to no-op in memory
    async def _no_remote_load(u):
        return None
    async def _no_remote_save(r):
        return None
    sh._remote_load = _no_remote_load
    sh._remote_save = _no_remote_save

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "rl_env_flag":
            os.environ.pop("TEST_RL_FLAG", None)
            if req.get("val") is not None:
                os.environ["TEST_RL_FLAG"] = req["val"]
            print(_dumps({"flag": rrl._env_flag("TEST_RL_FLAG", req.get("default", "1"))}))
            continue

        if op == "rl_init_config":
            for k in ("RATE_LIMIT_REDIS_URL", "RATE_LIMIT_REDIS_PREFIX", "RATE_LIMIT_DISTRIBUTED"):
                os.environ.pop(k, None)
            if req.get("redis_url_env"):
                os.environ["RATE_LIMIT_REDIS_URL"] = req["redis_url_env"]
            if req.get("prefix_env"):
                os.environ["RATE_LIMIT_REDIS_PREFIX"] = req["prefix_env"]
            if req.get("distributed_env") is not None:
                os.environ["RATE_LIMIT_DISTRIBUTED"] = req["distributed_env"]
            try:
                lim = rrl.RedisSlidingWindowLimiter(
                    req["window_s"], req["max_requests"],
                    redis_url=req.get("redis_url_arg"), prefix=req.get("prefix_arg"),
                )
                print(_dumps({"ok": True, "url": lim._url, "prefix": lim._prefix, "enabled": lim._enabled}))
            except ValueError as exc:
                print(_dumps({"ok": False, "error": str(exc)}))
            continue

        if op == "rl_reset":
            rl_store.clear()
            print(_dumps({"ok": True}))
            continue

        if op == "rl_check":
            now_clock[0] = float(req["now_ts"])
            fake = _FakeRedis(rl_store)
            lim = rrl.RedisSlidingWindowLimiter(req["window_s"], req["max_requests"], redis_url="rediss://x", prefix=req["prefix"])
            lim._redis = fake
            lim._enabled = True
            rrl.aioredis = object()
            dec = await lim.check(req["key"])
            assert fake.last_pipe is not None
            print(_dumps({
                "rkey": fake.last_pipe._key,
                "expire_s": fake.last_pipe._exp,
                "allowed": dec.allowed,
                "remaining": dec.remaining,
                "reset_epoch": dec.reset_epoch,
                "retry_after_s": dec.retry_after_s,
            }))
            continue

        if op == "registry_lookup":
            entries = {e["service_id"]: e for e in req.get("entries", [])}
            def _fn(sid, with_path=True):
                e = entries.get(sid)
                if not e:
                    return ""
                if e["raises"]:
                    raise RuntimeError("boom")
                return e["url_with_path"] if with_path else e["url_without_path"]
            reg._get_service_endpoint = (lambda: _fn) if req.get("available", True) else (lambda: None)
            print(_dumps({"url": reg._registry_url(req["service_id"]), "origin": reg._registry_origin(req["service_id"])}))
            continue

        if op == "authed_json_object":
            app_mod._verify_client_auth = lambda r, k: bool(req.get("authed", False))
            try:
                await seam_mod.authed_json_object(
                    Request(raw_body=req.get("raw_body", "")),
                    None,
                    invalid_json=req.get("invalid_json", "Invalid JSON"),
                    not_object=req.get("not_object", "Expected object"),
                )
                print(_dumps({"ok": True, "status": 200}))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        if op == "sync_normalize_platform":
            print(_dumps({"platform": sh._normalize_platform(req.get("raw", ""))}))
            continue

        if op == "sync_supabase_env":
            os.environ["SUPABASE_URL"] = req.get("url", "")
            os.environ["SUPABASE_SERVICE_ROLE_KEY"] = req.get("key", "")
            u, k = sh._supabase_env()
            print(_dumps({"valid": bool(u and k)}))
            continue

        if op == "sync_reset":
            sh._state_by_user.clear()
            print(_dumps({"ok": True}))
            continue

        if op == "sync_upsert":
            now_clock[0] = float(req.get("now_ms", 1700000000000)) / 1000.0
            ukey = req.get("user_key")
            async def _fake_id(r, _u=ukey):
                return _u
            sh._identity_or_none = _fake_id
            body = types.SimpleNamespace(
                v=1,
                protocolVersion=None,
                domain=req.get("domain", ""),
                deviceId=req.get("deviceId") or None,
                platform=req.get("platform") or None,
                updatedAt=req.get("updatedAt"),
                revision=req.get("revision"),
                payload=req.get("payload"),
            )
            try:
                res = await sh._upsert_sync_state(Request(), body)
                if res.get("status") == "guest-local-only":
                    print(_dumps({"ok": True, "status": 200, "status_str": "guest-local-only", "synced": False}))
                else:
                    env = res["envelope"]
                    print(_dumps({
                        "ok": True, "status": 200, "synced": res["synced"], "accepted": res["accepted"],
                        "domain": env["domain"], "deviceId": env["deviceId"], "platform": env["platform"],
                        "updatedAt": env["updatedAt"], "revision": env["revision"],
                    }))
            except HTTPException as exc:
                print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            continue

        if op == "sync_state":
            ukey = req.get("user_key", "")
            async def _fake_id2(r, _u=ukey):
                return _u
            sh._identity_or_none = _fake_id2
            st = await sh.get_sync_state(Request())
            print(_dumps({
                "domains": [{"domain": e["domain"], "updatedAt": e["updatedAt"], "platform": e["platform"]} for e in st["envelopes"]],
                "pref_keys": list(st["preferences"].keys()),
            }))
            continue

        if op == "validate_customer":
            if has_pydantic:
                try:
                    c = sd.CustomerFields.model_validate(req.get("payload"))
                    print(_dumps({
                        "ok": True, "name": c.name, "email": c.email, "tier": c.tier, "status": c.status,
                        "mrr": f"{float(c.mrr):.2f}", "tokensUsed": c.tokens_used, "tokenLimit": c.token_limit,
                        "connectedRepos": c.connected_repos, "isDeveloperEligible": c.is_developer_eligible,
                    }))
                except Exception:
                    print(_dumps({"ok": False}))
            else:
                print(_dumps(_validate_customer_stdlib(req.get("payload"))))
            continue

        if op == "change_platform":
            if has_pydantic:
                base_raw = {
                    "runtimeFeatureFlags": {"maintenance_mode": False, "beta_ui": False},
                    "platformConfig": {
                        "maintenanceMode": False,
                        "maintenanceMessage": "",
                        "announcementBanner": {"active": False, "message": "hello", "level": "info"},
                        "allowNewSignups": True,
                        "defaultModelId": "m1",
                        "modelPolicies": {
                            "m1": {"enabled": True, "minTier": "Free"},
                            "m2": {"enabled": True, "minTier": "Pro"},
                        },
                    },
                }
                base_cfg = sd.PlatformConfig.model_validate(
                    {**base_raw["platformConfig"], "featureFlags": dict(base_raw["runtimeFeatureFlags"])}
                ).model_dump()
                rev = "2026-12-30T00:00:00Z" if req.get("has_revision", True) else ""
                async def _fake_pstate(_c=base_cfg, _r=base_raw, _rev=rev):
                    return json.loads(json.dumps(_c)), json.loads(json.dumps(_r)), _rev
                async def _fake_rows(method, table, params, body=None):
                    return [{"id": "global"}]
                sd.platform_state = _fake_pstate
                sd._rows = _fake_rows
                # Provide core.feature_flag_service with empty RUNTIME_FLAG_NAMES
                core_pkg = types.ModuleType("core")
                ffs = types.ModuleType("core.feature_flag_service")
                ffs.RUNTIME_FLAG_NAMES = frozenset()
                ffs.get_all_flags = lambda: {}
                sys.modules["core"] = core_pkg
                sys.modules["core.feature_flag_service"] = ffs
                try:
                    kw = {req["mode"]: req["patch"]}
                    out = await sd.change_platform(**kw)
                    print(_dumps({
                        "ok": True, "status": 200,
                        "maintenanceMode": out["maintenanceMode"],
                        "defaultModelId": out["defaultModelId"],
                        "banner_active": out["announcementBanner"]["active"],
                        "banner_level": out["announcementBanner"]["level"],
                        "policy_m1_enabled": out["modelPolicies"]["m1"]["enabled"],
                        "policy_m1_tier": out["modelPolicies"]["m1"]["minTier"],
                        "flag_maintenance_mode": out["featureFlags"]["maintenance_mode"],
                        "flag_beta_ui": out["featureFlags"]["beta_ui"],
                    }))
                except HTTPException as exc:
                    print(_dumps({"ok": False, "status": exc.status_code, "detail": exc.detail}))
            else:
                print(_dumps(_apply_platform_stdlib(req["mode"], req["patch"], bool(req.get("has_revision", True)))))
            continue

        print(_dumps({"error": f"unknown_op:{op}"}))


if __name__ == "__main__":
    asyncio.run(_run())

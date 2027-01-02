#!/usr/bin/env python3
"""Reference Python runner for M44 gateway_media_and_prefs parity suite."""
from __future__ import annotations

import asyncio
import base64
import copy
import hmac
import importlib.util
import json
import logging
import os
import sys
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

    fa = types.ModuleType("fastapi")
    class APIRouter:
        def __init__(self, *a, **kw): pass
        def post(self, *a, **kw): return lambda f: f
        def get(self, *a, **kw): return lambda f: f
    fa.APIRouter = APIRouter
    fa.BackgroundTasks = object
    fa.HTTPException = Exception
    fa.Request = object
    class Response:
        def __init__(self, status_code=200): self.status_code = status_code
    fa.Response = Response
    fa.status = types.SimpleNamespace(HTTP_503_SERVICE_UNAVAILABLE=503, HTTP_401_UNAUTHORIZED=401, HTTP_400_BAD_REQUEST=400)
    sys.modules["fastapi"] = fa

    pool_mod = types.ModuleType("gateway.service.pool")
    pool_mod.configured_provider_key = lambda p: ""
    pool_mod.primary_key_env = lambda p: f"{p.upper()}_API_KEY"
    pool_mod.squad = None
    sys.modules["gateway.service.pool"] = pool_mod

    adapters_mod = types.ModuleType("gateway.service.providers.adapters")
    adapters_mod.PROVIDER_CONFIGS = {"gemini": {"default_model": "gemini-flash-lite-latest"}}
    adapters_mod.forward_chat_completion = None
    adapters_mod.forward_stealth_webhook = None
    sys.modules["gateway.service.providers.adapters"] = adapters_mod

    sb_box = ["", ""]
    sync_mod = types.ModuleType("gateway.service.sync_hub")
    sync_mod._sb_request = None
    sync_mod._supabase_env = lambda: (sb_box[0], sb_box[1])
    sys.modules["gateway.service.sync_hub"] = sync_mod

    prod_box = [False]
    default_prefs_box = [{}]
    storage_mod = types.ModuleType("gateway.service.storage")
    storage_mod._MEM_FALLBACK = {"preferences": {}}
    storage_mod._default_prefs = lambda: copy.deepcopy(default_prefs_box[0])
    storage_mod._is_production_storage_env = lambda: prod_box[0]
    sys.modules["gateway.service.storage"] = storage_mod

    for name, rel in (
        ("gateway.service.keygen", "service/keygen.py"),
        ("gateway.service.auth_identity", "service/auth_identity.py"),
        ("gateway.service.image_cache", "service/image_cache.py"),
        ("gateway.service.preference_store", "service/preference_store.py"),
        ("gateway.service.image_generation", "service/image_generation.py"),
        ("gateway.service.telegram_webhook", "service/telegram_webhook.py"),
    ):
        spec = importlib.util.spec_from_file_location(name, GW / rel)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = "gateway.service"
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return (
        sys.modules["gateway.service.preference_store"],
        sys.modules["gateway.service.image_generation"],
        sys.modules["gateway.service.telegram_webhook"],
        sb_box,
        prod_box,
        default_prefs_box,
        storage_mod,
        fa.Response,
    )


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main() -> None:
    ps, ig, tw, sb_box, prod_box, default_prefs_box, storage_mod, FakeResp = _load_modules()

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "pref_cloud":
            sb_box[0] = req.get("sb_url", "")
            sb_box[1] = req.get("sb_key", "")
            for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_KEY", "ENV", "ENVIRONMENT", "RENDER"):
                os.environ.pop(k, None)
            if req.get("has_any_sb_env"):
                os.environ["SUPABASE_URL"] = "https://configured"
            if req.get("env"):
                os.environ["ENV"] = req["env"]
            if req.get("environment"):
                os.environ["ENVIRONMENT"] = req["environment"]
            if req.get("render"):
                os.environ["RENDER"] = req["render"]
            try:
                use_cloud = ps._cloud(req.get("user_id", ""))
                print(_dumps({"ok": True, "use_cloud": use_cloud, "error": ""}))
            except ps.PreferenceStoreUnavailable as exc:
                print(_dumps({"ok": False, "use_cloud": False, "error": str(exc)}))
            continue

        if op == "guest_memory_fallback":
            prod_box[0] = bool(req.get("is_prod", False))
            os.environ["SUPREMEAI_DB_PATH"] = req.get("db_path", "")
            os.environ["SUPREMEAI_DATA_DIR"] = req.get("data_dir", "")
            print(_dumps({"fallback": ps._guest_uses_memory_fallback()}))
            continue

        if op == "pref_patch":
            try:
                out = ps._patch(req.get("value"))
                print(_dumps({"ok": True, "patch": out}))
            except ps.PreferenceValidationError as exc:
                print(_dumps({"ok": False, "error": exc.client_message}))
            continue

        if op == "pref_contains":
            print(_dumps({"contains": ps._contains(req.get("actual"), req.get("desired"))}))
            continue

        if op == "pref_memory_save":
            storage_mod._MEM_FALLBACK["preferences"].clear()
            default_prefs_box[0] = copy.deepcopy(req.get("current", {}))
            saved = ps._memory_save("guest-test", req.get("patch", {}))
            print(_dumps({"preferences": saved["preferences"]}))
            continue

        if op == "image_validate":
            try:
                p, c = ig._validate(req.get("prompt"), req.get("n"))
                print(_dumps({"ok": True, "prompt": p, "count": c, "error": ""}))
            except ValueError as exc:
                print(_dumps({"ok": False, "prompt": "", "count": 0, "error": str(exc)}))
            continue

        if op == "image_resolve_model":
            resolved = (req.get("model") or "").strip() or ig.DEFAULT_MODEL
            if len(resolved) > 200 or "/" not in resolved:
                print(_dumps({"ok": False, "model": "", "error": "model must be a HuggingFace model id like 'org/name'"}))
            else:
                print(_dumps({"ok": True, "model": resolved, "error": ""}))
            continue

        if op == "image_classify_hf":
            # Execute the exact response classification from unmodified `_hf_generate_once` via a mock httpx client
            status_code = int(req.get("status_code", 200))
            ct = req.get("content_type", "")
            body = base64.b64decode(req.get("body_b64", "")) if req.get("body_b64") else b""

            class _Resp:
                def __init__(self):
                    self.status_code = status_code
                    self.headers = {"content-type": ct}
                    self.content = body
                def json(self): return {}

            class _Client:
                def __init__(self, *a, **kw): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *a): pass
                async def post(self, *a, **kw): return _Resp()

            sys.modules["httpx"].AsyncClient = _Client
            try:
                asyncio.run(ig._hf_generate_once("p", ig.DEFAULT_MODEL, "k", transport="mock"))
                print(_dumps({"ok": True, "error": ""}))
            except ig.ImageGenerationUnavailable as exc:
                print(_dumps({"ok": False, "error": str(exc)}))
            continue

        if op == "image_build_response":
            imgs = [ig.GeneratedImage(b64_json=b, model=req.get("model", "")) for b in req.get("images", [])]
            print(_dumps(ig.build_response(imgs, created=int(req.get("created", 1700000000)))))
            continue

        if op == "code_to_image_validate":
            prompt = (req.get("prompt") or "").strip()
            aspect_raw = req.get("aspect_ratio")
            if not prompt:
                print(_dumps({"ok": False, "status_code": 400, "prompt": "", "aspect_ratio": None, "detail": "prompt is required."}))
            elif len(prompt) > 1000:
                print(_dumps({"ok": False, "status_code": 400, "prompt": "", "aspect_ratio": None, "detail": "prompt is too long."}))
            else:
                aspect = aspect_raw if aspect_raw in {"1:1", "16:9", "9:16"} else None
                print(_dumps({"ok": True, "status_code": 200, "prompt": prompt, "aspect_ratio": aspect, "detail": ""}))
            continue

        if op == "telegram_allowed_chats":
            os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = req.get("raw", "")
            res = tw._allowed_chat_ids()
            if res is None:
                print(_dumps({"unrestricted": True, "ids": []}))
            else:
                print(_dumps({"unrestricted": False, "ids": sorted(res)}))
            continue

        if op == "telegram_webhook_gate":
            os.environ["TELEGRAM_BOT_TOKEN"] = req.get("bot_token", "")
            os.environ["TELEGRAM_WEBHOOK_SECRET"] = req.get("webhook_secret", "")
            os.environ["TELEGRAM_ALLOWED_CHAT_IDS"] = req.get("allowed_env", "")
            upd = req.get("update")
            captured = []

            class _Req:
                headers = {"X-Telegram-Bot-Api-Secret-Token": req.get("received_secret", "")}
                async def json(self): return upd

            class _BG:
                def add_task(self, fn, chat_id, text, msg_id):
                    clean = text
                    for tag in tw.TRIGGER_TAGS:
                        clean = clean.replace(tag, "").strip()
                    captured.append(clean)

            res = asyncio.run(tw.telegram_webhook(_Req(), _BG()))
            if isinstance(res, FakeResp):
                print(_dumps({"http_status": res.status_code, "status_label": "", "cleaned_prompt": ""}))
            else:
                print(_dumps({
                    "http_status": 200,
                    "status_label": res.get("status", ""),
                    "cleaned_prompt": captured[0] if captured else "",
                }))
            continue

        if op == "telegram_chunk":
            text = req.get("text", "")
            chunks = [text[i:i + 3800] for i in range(0, len(text), 3800)] if len(text) > 3800 else [text]
            print(_dumps({"count": len(chunks), "lengths": [len(c) for c in chunks], "first_prefix": chunks[0] if chunks else ""}))
            continue

        if op == "telegram_extract_reply":
            code = int(req.get("status_code", 200))
            body = req.get("body")
            # Run unmodified `query_strategy_ai` with a mocked stealth webhook returning (code, body)
            os.environ["STEALTH_WEBHOOK_URL"] = "https://mock"
            async def _fake_stealth(*a, **kw): return (code, body)
            tw.forward_stealth_webhook = _fake_stealth
            class _EmptySquad:
                def get_candidate_slots(self): return []
            tw.squad = _EmptySquad()
            fallback_msg = "⚠️ দুঃখিত, এই মুহূর্তে কোনো এআই প্রোভাইডার উপলব্ধ নেই। অনুগ্রহ করে কিছুক্ষণ পর চেষ্টা করুন।"
            got = asyncio.run(tw.query_strategy_ai("test"))
            print(_dumps({"reply": "" if got == fallback_msg else got}))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

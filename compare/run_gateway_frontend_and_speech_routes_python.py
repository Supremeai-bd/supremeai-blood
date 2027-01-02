#!/usr/bin/env python3
"""Reference Python runner for M57 gateway_frontend_and_speech_routes parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail=None, headers=None):
        self.status_code = status_code
        self.detail = detail
        self.headers = headers or {}


class _FakeRouter:
    def __init__(self, *a, **kw):
        self.routes = []

    def _dec(self, *a, **kw):
        return lambda fn: fn

    get = post = put = patch = delete = _dec


def _load_modules():
    for pkg in ("gateway", "gateway.service", "gateway.service.providers"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    fa = types.ModuleType("fastapi")
    fa.APIRouter = _FakeRouter
    fa.Header = lambda *a, **kw: None
    fa.HTTPException = _FakeHTTPException
    fa.Request = object
    fa.Response = object
    sys.modules["fastapi"] = fa
    pyd = types.ModuleType("pydantic")
    class _BM:
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
    pyd.BaseModel = _BM
    sys.modules["pydantic"] = pyd

    ad = types.ModuleType("gateway.service.providers.adapters")
    ad.PROVIDER_CONFIGS = {"groq": {"default_model": "m1"}}
    sys.modules["gateway.service.providers.adapters"] = ad

    seam_state = {"llm_raw": ""}
    rs = types.ModuleType("gateway.service.route_seam")
    class _Slot:
        api_key = "k"
    class _Squad:
        def get_candidate_slots(self):
            return [("groq", _Slot())]
        def report_success(self, *a, **kw):
            pass
    async def _fwd(*a, **kw):
        return 200, {"choices": [{"message": {"content": seam_state["llm_raw"]}}]}, 5.0
    rs.seam = lambda name: _Squad() if name == "squad" else _fwd
    sys.modules["gateway.service.route_seam"] = rs

    fcs_spec = importlib.util.spec_from_file_location(
        "gateway.service.frontend_compat_speech", str(GW / "service" / "frontend_compat_speech.py"),
    )
    fcs = importlib.util.module_from_spec(fcs_spec)
    sys.modules["gateway.service.frontend_compat_speech"] = fcs
    fcs_spec.loader.exec_module(fcs)

    tr_spec = importlib.util.spec_from_file_location(
        "gateway.service.translation_routes", str(GW / "service" / "translation_routes.py"),
    )
    tr = importlib.util.module_from_spec(tr_spec)
    sys.modules["gateway.service.translation_routes"] = tr
    tr_spec.loader.exec_module(tr)

    return fcs, tr, seam_state


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    fcs, tr, seam_state = _load_modules()
    init_cache = list(tr._LOCAL_TRANSLATION_CACHE.items())
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "extract_bearer":
            auth = req.get("auth", "")
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else req.get("x_key", "").strip()
            out.append(_dump({"token": tok}))

        elif op == "require_gh_admin":
            import hmac
            sk = req.get("superadmin_key", "")
            xk = req.get("x_superadmin_key", "")
            ok = bool((sk and xk and hmac.compare_digest(xk, sk)) or req.get("admin_token_ok"))
            out.append(_dump({"ok": ok}))

        elif op == "tts_voice":
            text = (req.get("text") or "").strip()
            if not text:
                out.append(_dump({"detail": "Missing 'text' field for speech synthesis.", "ok": False, "status_code": 400, "voice": ""}))
            else:
                voice = req.get("voice") or "en-US-AriaNeural"
                if any("\u0980" <= c <= "\u09ff" for c in text):
                    voice = req.get("voice") or "bn-BD-PradeepNeural"
                out.append(_dump({"detail": "", "ok": True, "status_code": 200, "voice": voice}))

        elif op == "collect_stt_keys":
            env_map = req.get("env") or {}
            saved = {}
            for k, v in env_map.items():
                saved[k] = os.environ.get(k)
                os.environ[k] = v
            try:
                ks = fcs._collect_gateway_stt_keys(tuple(req.get("prefixes") or []))
            finally:
                for k, old in saved.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old
            out.append(_dump({"keys": ks}))

        elif op == "plan_transcribe":
            raw_audio = str(req.get("audioData") or "").strip()
            if not raw_audio:
                if not (req.get("raw_groq_env") or req.get("raw_openai_env")):
                    out.append(_dump({
                        "clean_b64": "", "clean_mime": "",
                        "detail": "Speech-to-text service is unconfigured on this gateway. Set GROQ_API_KEY or OPENAI_API_KEY to enable Whisper transcription.",
                        "ext": "", "iso_lang": "", "ok": False, "status_code": 503,
                    }))
                else:
                    out.append(_dump({
                        "clean_b64": "", "clean_mime": "",
                        "detail": "Missing 'audioData' field for speech transcription.",
                        "ext": "", "iso_lang": "", "ok": False, "status_code": 400,
                    }))
                continue
            if not req.get("has_any_stt_keys"):
                out.append(_dump({
                    "clean_b64": "", "clean_mime": "",
                    "detail": "Speech-to-text service is unconfigured on this gateway. Set GROQ_API_KEY, OPENAI_API_KEY, or GEMINI_API_KEY.",
                    "ext": "", "iso_lang": "", "ok": False, "status_code": 503,
                }))
                continue
            if raw_audio.startswith("data:") and "," in raw_audio:
                raw_audio = raw_audio.split(",", 1)[1]
            clean_b64 = "".join(raw_audio.split())
            if len(clean_b64) > 16_000_000:
                out.append(_dump({
                    "clean_b64": "", "clean_mime": "",
                    "detail": "Audio payload exceeds 12 MB transcription limit.",
                    "ext": "", "iso_lang": "", "ok": False, "status_code": 413,
                }))
                continue
            raw_mime = str(req.get("mimeType") or "audio/webm").split(";")[0].strip().lower()
            ext_map = {
                "audio/webm": "webm", "audio/mp4": "m4a", "audio/m4a": "m4a",
                "audio/x-m4a": "m4a", "audio/ogg": "ogg", "audio/mpeg": "mp3",
                "audio/mp3": "mp3", "audio/wav": "wav", "audio/flac": "flac",
            }
            ext = ext_map.get(raw_mime, "webm")
            clean_mime = "audio/mpeg" if raw_mime == "audio/mp3" else (raw_mime if raw_mime in ext_map else "audio/webm")
            iso_cand = str(req.get("language") or "").strip().lower().split("-")[0]
            iso_lang = iso_cand if (len(iso_cand) == 2 and iso_cand.isalpha()) else ""
            out.append(_dump({
                "clean_b64": clean_b64, "clean_mime": clean_mime, "detail": "",
                "ext": ext, "iso_lang": iso_lang, "ok": True, "status_code": 200,
            }))

        elif op == "trans_reset":
            tr._LOCAL_TRANSLATION_CACHE.clear()
            for k, v in init_cache:
                tr._LOCAL_TRANSLATION_CACHE[k] = v
            tr._MAX_LOCAL_TRANSLATION_ENTRIES = int(req.get("max_entries", 4096))
            out.append(_dump({"ok": True}))

        elif op == "translate":
            seam_state["llm_raw"] = req.get("llm_raw", "")
            os.environ.pop("REDIS_URL", None)
            treq = tr.TranslationRequest(key=req.get("key", ""), target_lang=req.get("target_lang", ""))
            try:
                res = asyncio.run(tr.dynamic_ai_translate(treq))
                out.append(_dump({
                    "cache_size": len(tr._LOCAL_TRANSLATION_CACHE),
                    "cached": bool(res.get("cached")),
                    "detail": "",
                    "fallback": bool(res.get("fallback", False)),
                    "ok": True,
                    "source": str(res.get("source", "")),
                    "status_code": 200,
                    "target_lang": str(res.get("target_lang", "")),
                    "translation": str(res.get("translation", "")),
                }))
            except _FakeHTTPException as exc:
                t_norm = (req.get("target_lang") or "en").strip().lower()
                out.append(_dump({
                    "cache_size": len(tr._LOCAL_TRANSLATION_CACHE),
                    "cached": False,
                    "detail": exc.detail,
                    "fallback": False,
                    "ok": False,
                    "source": "",
                    "status_code": exc.status_code,
                    "target_lang": t_norm,
                    "translation": "",
                }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

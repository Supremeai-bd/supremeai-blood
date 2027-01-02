#!/usr/bin/env python3
"""Generate deterministic parity corpus for M57 gateway_frontend_and_speech_routes."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "gateway_frontend_and_speech_routes.txt"

ops: list[dict] = []

# 1. _extract_bearer & require_github_admin
ops.append({"op": "extract_bearer", "auth": "BEARER   tok123  ", "x_key": "fallback"})
ops.append({"op": "extract_bearer", "auth": "Basic abc", "x_key": "  xkey-9  "})
ops.append({"op": "require_gh_admin", "superadmin_key": "s1", "x_superadmin_key": "s1", "admin_token_ok": False})
ops.append({"op": "require_gh_admin", "superadmin_key": "s1", "x_superadmin_key": "s2", "admin_token_ok": False})
ops.append({"op": "require_gh_admin", "superadmin_key": "", "x_superadmin_key": "", "admin_token_ok": True})

# 2. TTS voice selection
ops.append({"op": "tts_voice", "text": "   ", "voice": ""})
ops.append({"op": "tts_voice", "text": "Hello world", "voice": ""})
ops.append({"op": "tts_voice", "text": "Hello বাংলা!", "voice": ""})
ops.append({"op": "tts_voice", "text": "বাংলা", "voice": "bn-BD-NabanitaNeural"})

# 3. _collect_gateway_stt_keys
ops.append({"op": "collect_stt_keys", "prefixes": ["GROQ_API_KEY", "ALT_STT_KEY"], "env": {
    "GROQ_API_KEY": " 'short', \"gsk_validkey12345\" ",
    "GROQ_API_KEYS": "gsk_validkey12345, gsk_secondkey6789",
    "GROQ_API_KEY_1": "gsk_numbered_0001",
    "GROQ_API_KEY_10": "gsk_numbered_0010",
    "ALT_STT_KEY_2": "alt_valid_key_222",
}})

# 4. transcribe preflight (incl. empty audioData quirk & MIME/language normalization)
ops.append({"op": "plan_transcribe", "audioData": "", "raw_groq_env": "", "raw_openai_env": "", "has_any_stt_keys": True})  # 503 even if has_any_stt_keys!
ops.append({"op": "plan_transcribe", "audioData": "   ", "raw_groq_env": "gsk_123456789012", "raw_openai_env": "", "has_any_stt_keys": True})  # 400
ops.append({"op": "plan_transcribe", "audioData": "YWJj", "raw_groq_env": "", "raw_openai_env": "", "has_any_stt_keys": False})  # 503
ops.append({"op": "plan_transcribe", "audioData": "data:audio/mp3;base64, YW Jj\n", "mimeType": "audio/mp3; codecs=mp3", "language": "BN-bd", "has_any_stt_keys": True})
ops.append({"op": "plan_transcribe", "audioData": "YWJj", "mimeType": "audio/x-m4a", "language": "en-US", "has_any_stt_keys": True})
ops.append({"op": "plan_transcribe", "audioData": "YWJj", "mimeType": "application/octet-stream", "language": "eng", "has_any_stt_keys": True})

# 5. translation_routes LRU + validation + anti-cache-poisoning
ops.append({"op": "trans_reset", "max_entries": 11})
ops.append({"op": "translate", "key": "", "target_lang": "bn"})
ops.append({"op": "translate", "key": "Hello", "target_lang": "EN"})
ops.append({"op": "translate", "key": "a" * 241, "target_lang": "bn"})
ops.append({"op": "translate", "key": "line1\nline2", "target_lang": "bn"})
ops.append({"op": "translate", "key": "Hello", "target_lang": "english"})
ops.append({"op": "translate", "key": "settings", "target_lang": "bn"})  # preloaded hit!
ops.append({"op": "translate", "key": "Hello", "target_lang": "es", "llm_raw": "  \"Hola\"  "})  # miss -> cached (size 11)
ops.append({"op": "translate", "key": "Hello", "target_lang": "es", "llm_raw": "Ignored"})  # hit from memory!
ops.append({"op": "translate", "key": "Poison", "target_lang": "fr", "llm_raw": "poison"})  # same as key -> fallback, NOT cached!
ops.append({"op": "translate", "key": "Multi", "target_lang": "fr", "llm_raw": "a\nb"})  # newline -> fallback, NOT cached!
ops.append({"op": "translate", "key": "World", "target_lang": "zh-hans", "llm_raw": "世界"})  # evicts oldest -> stays 11!

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

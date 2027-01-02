#!/usr/bin/env python3
"""Generate deterministic parity corpus for M53 chat_completion_core."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "chat_completion_core.txt"

ops: list[dict] = []

# 1. _core_api_base (prod fail-closed, trailing slashes, empty ENVIRONMENT shadows ENV)
ops.append({"op": "core_api_base", "core_api_url": "  https://core.supremeai.io///  ", "has_environment": True, "environment": "production", "env_fallback": "prod"})
ops.append({"op": "core_api_base", "core_api_url": "", "has_environment": True, "environment": "production", "env_fallback": ""})
ops.append({"op": "core_api_base", "core_api_url": "", "has_environment": False, "environment": "", "env_fallback": "PROD"})
ops.append({"op": "core_api_base", "core_api_url": "", "has_environment": True, "environment": "", "env_fallback": "prod"})  # empty ENVIRONMENT shadows ENV!
ops.append({"op": "core_api_base", "core_api_url": "", "has_environment": True, "environment": "staging", "env_fallback": "prod"})

# 2. _forward_agent_request classification & header passthrough
ops.append({"op": "agent_forward", "base": None, "auth_header": "Bearer tok", "core_key_header": "k1"})
ops.append({"op": "agent_forward", "base": "https://core", "http_error_name": "ConnectTimeout", "auth_header": "Bearer tok"})
ops.append({"op": "agent_forward", "base": "https://core", "status_code": 200, "json_valid": False})
ops.append({"op": "agent_forward", "base": "https://core", "status_code": 503, "json_valid": True, "payload": {"detail": "internal"}})
ops.append({"op": "agent_forward", "base": "https://core", "status_code": 403, "json_valid": True, "payload": {"detail": "forbidden"}})
ops.append({"op": "agent_forward", "base": "https://core", "status_code": 422, "json_valid": True, "payload": ["err1", "err2"]})
ops.append({"op": "agent_forward", "base": "https://core", "status_code": 200, "json_valid": True, "payload": [1, 2, 3]})
ops.append({"op": "agent_forward", "base": "https://core", "status_code": 200, "json_valid": True, "payload": {"ok": True}, "auth_header": "Bearer abc", "core_key_header": "key-9"})

# 3. _fetch_untrusted_web_contexts positional fail-open combinations
for hw, wr, wv, hu, ur, uv in [
    (False, False, None, False, False, None),
    (True, False, "web-block", False, False, None),
    (False, False, None, True, False, "url-block"),
    (True, False, "web-block", True, False, "url-block"),
    (True, True, "web-block", True, False, "url-block"),
    (True, False, "web-block", True, True, "url-block"),
    (True, True, "web-block", True, True, "url-block"),
]:
    ops.append({"op": "untrusted_contexts", "has_web": hw, "web_raises": wr, "web_val": wv, "has_url": hu, "url_raises": ur, "url_val": uv})

# 4. tool_loop header filter
ops.append({"op": "filter_headers", "headers": [
    {"k": "Content-Type", "v": "application/json"},
    {"k": "content-length", "v": "123"},
    {"k": "X-SupremeAI-Provider", "v": "groq"},
    {"k": "Server-Timing", "v": "auth;dur=1"},
]})

# 5. Trivial fast-path gate
for hfe, fe, env, st, sm, att, ti in [
    (False, "", "production", False, False, False, False),
    (False, "", "staging", False, False, False, False),
    (True, "YES", "staging", False, False, False, False),
    (True, "0", "production", False, False, False, False),
    (False, "", "production", True, False, False, False),
    (False, "", "production", False, True, False, False),
    (False, "", "production", False, False, True, False),
    (False, "", "production", False, False, False, True),
]:
    ops.append({"op": "trivial_gate", "has_flag_env": hfe, "flag_env": fe, "environment": env, "stateful": st, "stream": sm, "had_attachments": att, "is_tool_iteration": ti})

# 6. Model & preferred provider resolution
PROVS = ["groq", "cerebras", "gemini", "openrouter"]
for case in [
    {"model": None, "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": False, "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": True},  # falsy non-str coerces!
    {"model": 0, "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},  # falsy 0 coerces!
    {"model": 123, "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},  # truthy int -> 400!
    {"model": "   ", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supremeai-web", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supremeai-web", "has_image": False, "has_stealth_url": True, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supremeai-web", "has_image": True, "has_stealth_url": True, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supremeai-web", "has_image": False, "has_stealth_url": False, "api_fallback": True, "spark_prefers_gemini": False},
    {"model": "supremeai-api", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supremeai/cerebras", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supreme-spark", "has_image": True, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "supreme-reason", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "openrouter", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
    {"model": "custom-unknown", "has_image": False, "has_stealth_url": False, "api_fallback": False, "spark_prefers_gemini": False},
]:
    ops.append({"op": "model_route", "providers": PROVS, **case})

# 7. Content flattening, conv_id priority, personal memory gate, hard router
ops.append({"op": "flatten_content", "content": [{"type": "text", "text": "hello"}, {"type": "image"}, {"type": "text", "text": ""}, "raw", 42, {"text": "world"}]})
ops.append({"op": "conv_id", "body_conv": "", "body_sess": "s1", "hdr_conv": "hc1", "hdr_sess": "hs1"})
ops.append({"op": "conv_id", "body_conv": "", "body_sess": "", "hdr_conv": "", "hdr_sess": "hs1"})
ops.append({"op": "conv_id", "body_conv": "", "body_sess": "", "hdr_conv": "", "hdr_sess": ""})
ops.append({"op": "personal_memory_gate", "is_tool_iteration": False, "registered_user_id": "u1", "messages": [{"role": "user", "content": "remember me"}]})
ops.append({"op": "personal_memory_gate", "is_tool_iteration": False, "registered_user_id": "u1", "messages": [{"role": "user", "content": [{"type": "text", "text": "part"}]}]})
ops.append({"op": "personal_memory_gate", "is_tool_iteration": True, "registered_user_id": "u1", "messages": [{"role": "user", "content": "remember me"}]})
ops.append({"op": "hard_router", "candidates": ["groq", "gemini", "cerebras"], "router_mode": "hard", "preferred_provider": "gemini"})
ops.append({"op": "hard_router", "candidates": ["groq", "cerebras"], "router_mode": "hard", "preferred_provider": "gemini"})  # fallback when filtered empty!
ops.append({"op": "hard_router", "candidates": ["groq", "gemini"], "router_mode": "soft", "preferred_provider": "gemini"})

# 8. Stealth response wrapping & validity markers
ops.append({"op": "stealth_eval", "w_status": 200, "w_response": {"reply": "  clean answer  ", "source": "gemini"}})
ops.append({"op": "stealth_eval", "w_status": 200, "w_response": {"reply": "Pass health=ok to probe", "engine": "grok"}})  # false positive marker!
ops.append({"op": "stealth_eval", "w_status": 200, "w_response": {"choices": [{"message": {"content": "Web Session Active"}}], "error": "stub"}})
ops.append({"op": "stealth_eval", "w_status": 502, "w_response": {"error": "upstream down"}})
ops.append({"op": "stealth_eval", "w_status": 504, "w_response": None})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

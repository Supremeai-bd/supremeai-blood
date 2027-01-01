#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M44 gateway_media_and_prefs parity suite."""
from __future__ import annotations

import base64
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "gateway_media_and_prefs.txt"


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def main() -> None:
    cases: list[dict] = [
        # preference_store._cloud
        {"op": "pref_cloud", "user_id": "guest-abc", "sb_url": "https://sb", "sb_key": "k"},
        {"op": "pref_cloud", "user_id": "usr-0123456789ab", "sb_url": "https://sb", "sb_key": "k"},
        {"op": "pref_cloud", "user_id": "usr-0123456789ab", "sb_url": "", "sb_key": "", "has_any_sb_env": True},
        {"op": "pref_cloud", "user_id": "usr-0123456789ab", "sb_url": "", "sb_key": "", "env": "production"},
        {"op": "pref_cloud", "user_id": "usr-0123456789ab", "sb_url": "", "sb_key": ""},
        # preference_store._guest_uses_memory_fallback
        {"op": "guest_memory_fallback", "is_prod": False, "db_path": "", "data_dir": ""},
        {"op": "guest_memory_fallback", "is_prod": True, "db_path": "", "data_dir": ""},
        {"op": "guest_memory_fallback", "is_prod": True, "db_path": "/data/app.db", "data_dir": ""},
        # preference_store._patch
        {"op": "pref_patch", "value": "not-an-object"},
        {"op": "pref_patch", "value": {"studio_settings": {"language": " BN-BD "}, "hidden_tool_cards": ["t1", "t2", "t1"]}},
        {"op": "pref_patch", "value": {"studio_settings": "bad"}},
        {"op": "pref_patch", "value": {"voice_tts_config": {"language": "english_invalid"}}},
        {"op": "pref_patch", "value": {"hidden_tool_cards": ["ok", ""]}},
        {"op": "pref_patch", "value": {"action": "hide_tool", "tool_id": "calc"}},
        {"op": "pref_patch", "value": {"action": "delete_tool", "tool_id": "calc"}},
        {"op": "pref_patch", "value": {"action": "hide_tool", "tool_id": ""}},
        # preference_store._contains
        {"op": "pref_contains", "actual": {"a": 1, "nested": {"x": True, "y": 2}}, "desired": {"nested": {"x": True}}},
        {"op": "pref_contains", "actual": {"a": 1, "nested": {"x": False}}, "desired": {"nested": {"x": True}}},
        {"op": "pref_contains", "actual": {"a": [1, 2]}, "desired": {"a": [1, 2]}},
        # preference_store._memory_save
        {"op": "pref_memory_save", "current": {"hidden_tool_cards": ["x"], "theme": "dark"}, "patch": {"action": "hide_tool", "tool_id": "y", "theme": "light"}},
        {"op": "pref_memory_save", "current": {"hidden_tool_cards": ["x", "y"], "theme": "dark"}, "patch": {"action": "unhide_tool", "tool_id": "x"}},
        {"op": "pref_memory_save", "current": {"hidden_tool_cards": [], "theme": "dark"}, "patch": {"hidden_tool_cards": ["a"], "action": "hide_tool", "tool_id": "b"}},  # UB-170
        # image_generation._validate
        {"op": "image_validate", "prompt": "  a cat in Dhaka  ", "n": None},
        {"op": "image_validate", "prompt": "a cat", "n": 4},
        {"op": "image_validate", "prompt": "a cat", "n": 5},
        {"op": "image_validate", "prompt": "a cat", "n": True},
        {"op": "image_validate", "prompt": "   ", "n": 1},
        {"op": "image_validate", "prompt": "   " + ("a" * 1499), "n": 1},  # UB-171a
        # image_generation model validation
        {"op": "image_resolve_model", "model": ""},
        {"op": "image_resolve_model", "model": "black-forest-labs/FLUX.1-dev"},
        {"op": "image_resolve_model", "model": "badmodelwithoutslash"},
        {"op": "image_resolve_model", "model": "org/" + ("a" * 200)},
        # image_generation HF response classifier
        {"op": "image_classify_hf", "status_code": 401, "content_type": "application/json", "body_b64": ""},
        {"op": "image_classify_hf", "status_code": 503, "content_type": "application/json", "body_b64": ""},
        {"op": "image_classify_hf", "status_code": 500, "content_type": "text/plain", "body_b64": ""},
        {"op": "image_classify_hf", "status_code": 200, "content_type": "image/png", "body_b64": _b64(b"body")},
        {"op": "image_classify_hf", "status_code": 200, "content_type": "application/octet-stream", "body_b64": _b64(b"\x89PNGdata")},
        {"op": "image_classify_hf", "status_code": 200, "content_type": "IMAGE/WEBP", "body_b64": _b64(b"not-riff")},  # UB-171c
        {"op": "image_classify_hf", "status_code": 200, "content_type": "application/json", "body_b64": _b64(b'{"error":"loading"}')},
        # image_generation.build_response
        {"op": "image_build_response", "images": ["AAAA", "BBBB"], "model": "org/m1", "created": 1700000000},
        {"op": "image_build_response", "images": [], "model": "org/m1", "created": 1700000000},
        # telegram_webhook._allowed_chat_ids
        {"op": "telegram_allowed_chats", "raw": ""},
        {"op": "telegram_allowed_chats", "raw": " 100, -200, bad, 300, 100 "},
        {"op": "telegram_allowed_chats", "raw": "bad,nope"},
        # telegram_webhook gate + clean_prompt
        {"op": "telegram_webhook_gate", "bot_token": "", "webhook_secret": "s", "received_secret": "s", "update": {}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "wrong", "update": {}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": [1, 2]},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": {"message": {"photo": []}}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": {"message": {"text": "hi", "chat": {"id": True}}}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "allowed_env": "100,200", "update": {"message": {"text": "hi", "chat": {"id": 999, "type": "private"}}}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "allowed_env": "bad_only", "update": {"message": {"text": "hi", "chat": {"id": 100, "type": "private"}}}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": {"message": {"text": "random chatter", "chat": {"id": 100, "type": "group"}}}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": {"message": {"text": "/spark latency plan", "chat": {"id": 100, "type": "group"}}}},
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": {"message": {"text": "/SPARK latency plan", "chat": {"id": 100, "type": "group"}}}},  # UB-171b
        {"op": "telegram_webhook_gate", "bot_token": "t", "webhook_secret": "s", "received_secret": "s", "update": {"edited_message": {"text": "private idea", "chat": {"id": 55}}}},
        # telegram_chunk
        {"op": "telegram_chunk", "text": "short reply"},
        {"op": "telegram_chunk", "text": "x" * 7605},
        # telegram_extract_reply
        {"op": "telegram_extract_reply", "status_code": 200, "body": {"choices": [{"message": {"content": "  Strategy brief  "}}]}},
        {"op": "telegram_extract_reply", "status_code": 200, "body": {"choices": [], "reply": "  Relay reply  "}},
        {"op": "telegram_extract_reply", "status_code": 500, "body": {"reply": "ignored"}},
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

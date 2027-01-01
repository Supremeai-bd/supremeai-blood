#!/usr/bin/env python3
"""Deterministic corpus generator for M37 `chat_routing` parity."""
from __future__ import annotations

import hashlib
import hmac
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "chat_routing.txt"
SECRET = "test-secret-key-32-bytes-minimum!"


def _sign_key(client: str, quota: str = "standard", exp: str | None = None, entropy: str = "a" * 32) -> str:
    payload = (
        f"{client}.{quota}.{entropy}"
        if exp is None
        else f"{client}.{quota}.{entropy}.{exp}"
    )
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"sk-supreme-{payload}-{sig}"


def main() -> None:
    rows: list[dict] = []

    # 1. _spark_prefers_gemini
    for msgs, lp in [
        ([{"role": "user", "content": "Hello world"}], "bn-BD"),
        ([{"role": "user", "content": "Hello world"}], "en-US"),
        ([{"role": "user", "content": "আমি বাংলায় গান গাই"}], None),
        ([{"role": "user", "content": "Fix বাংলা bug in python function right now please"}], None),  # Latin > Bangla -> False
        ([{"role": "user", "content": "বাংলা"}], None),  # 5 Bangla chars < 6 -> False
        ([{"role": "user", "content": "more akkana golpo hunao"}], None),
        ([{"role": "user", "content": "What is the GDP of Bangladesh?"}], None),  # UB-154(b)
        ([{"role": "user", "content": "Explain Python list comprehensions"}], None),
        ([], None),
        ([{"role": "user", "content": "আমি বাংলায় গান গাই"}, {"role": "user", "content": [{"type": "text"}]}], None),
    ]:
        rows.append({"op": "spark_prefers_gemini", "messages": msgs, "language_pref": lp})

    # 2. _api_fallback_enabled
    for env in [{}, {"ENABLE_API_FALLBACK": "false"}, {"ENABLE_API_FALLBACK": "TRUE"}, {"ENABLE_API_FALLBACK": "1"}, {"ENABLE_API_FALLBACK": "yes"}, {"ENABLE_API_FALLBACK": "on"}, {"ENABLE_API_FALLBACK": "no"}]:
        rows.append({"op": "api_fallback_enabled", "env": env})

    # 3. Per-model + vision deadlines (incl. UB-154a explicit/seam tightening)
    for model, env, srd, sft, scn in [
        ("supreme-spark", {}, 15.0, 8.0, 8.0),
        ("supreme-core", {}, 15.0, 8.0, 8.0),
        ("supreme-reason", {}, 15.0, 8.0, 8.0),
        ("supreme-deep", {}, 15.0, 8.0, 8.0),
        ("unknown-model", {}, 15.0, 8.0, 8.0),
        # UB-154(a): explicit env tighter than budget (0.5 < 1.5) and wider (12.0 > 1.5)
        ("supreme-spark", {"CHAT_ROUTE_DEADLINE_S": "0.5"}, 15.0, 8.0, 8.0),
        ("supreme-spark", {"CHAT_ROUTE_DEADLINE_S": "12.0"}, 15.0, 8.0, 8.0),
        # UB-154(a): seam tighter than budget (0.8 < 1.5) + first_token floor 0.25 + connect cap
        ("supreme-spark", {}, 0.8, 0.1, 0.5),
        ("supreme-deep", {}, 15.0, 2.0, 1.0),
        # Vision overrides & capping (first_token <= route_deadline, connect <= first_token)
        ("supreme-spark", {"VISION_ROUTE_DEADLINE_S": "20", "VISION_FIRST_TOKEN_TIMEOUT_S": "45"}, 15.0, 8.0, 8.0),
        ("supreme-spark", {"VISION_ROUTE_DEADLINE_S": "5", "VISION_FIRST_TOKEN_TIMEOUT_S": "4"}, 15.0, 8.0, 8.0),
    ]:
        rows.append(
            {
                "op": "deadlines",
                "model": model,
                "env": env,
                "seam_route_deadline_s": srd,
                "seam_first_token_s": sft,
                "seam_connect_s": scn,
            }
        )

    # 4. _optional_int_env
    for env, names in [
        ({}, ["TEST_A", "TEST_B"]),
        ({"TEST_A": "42"}, ["TEST_A", "TEST_B"]),
        ({"TEST_A": "-7"}, ["TEST_A"]),
        ({"TEST_A": "not-an-int", "TEST_B": "19"}, ["TEST_A", "TEST_B"]),
        ({"TEST_A": "   ", "TEST_B": "0"}, ["TEST_A", "TEST_B"]),
    ]:
        rows.append({"op": "optional_int_env", "env": env, "names": names})

    # 5. _extract_user_id & _extract_registered_user_id (composing auth_identity + keygen!)
    env_sec = {"SUPREMEAI_MASTER_KEY": SECRET}
    now_s = 1700000000
    tok_user = _sign_key("usr-usr-0123456789ab")
    tok_admin = _sign_key("studio-admin")
    tok_guest = _sign_key("guest", quota="guest", exp=str(now_s + 3600))
    tok_expired = _sign_key("guest", quota="guest", exp=str(now_s - 10))
    tok_client = _sign_key("demoapp")

    for op in ("extract_user_id", "extract_registered_user_id"):
        for auth, xkey, cookie in [
            (f"Bearer {tok_user}", "", ""),
            (f"Bearer {tok_admin}", "", ""),
            (f"Bearer {tok_guest}", "", ""),
            ("", tok_user, ""),
            ("", "", tok_guest),
            ("", "", tok_expired),
            (f"Bearer {tok_client}", "", ""),
            ("Bearer   ", tok_user, ""),
        ]:
            rows.append(
                {
                    "op": op,
                    "env": env_sec,
                    "now_s": now_s,
                    "authorization": auth,
                    "x_supremeai_key": xkey,
                    "guest_cookie": cookie,
                }
            )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

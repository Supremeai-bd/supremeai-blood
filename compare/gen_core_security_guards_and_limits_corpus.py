#!/usr/bin/env python3
"""Deterministic corpus generator for Phase 3.2b `core_security_guards_and_limits`."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "core_security_guards_and_limits.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. codegen_gate
    for env, hatch, ctx in [
        ("production", "true", "tool_forge"),
        ("PROD", "1", "ephemeral"),
        ("development", "", "tool_forge"),
        ("development", "false", "tool_forge"),
        ("development", "yes", "tool_forge"),
        ("staging", "1", "tool_forge"),
    ]:
        ops.append({"op": "codegen_gate", "env": env, "hatch": hatch, "context": ctx})

    # 2. resource_guard (incl. UB-195a foo..bar.txt)
    roots = ["/app/supremeai_2.0", "/mnt/data", "/tmp/sandboxes", "/__w/supremeai/supremeai"]
    for p in [
        "/app/supremeai_2.0/src/main.py",
        "/mnt/data/report.json",
        "/app/supremeai_2.0/../etc/passwd",
        "/app/supremeai_2.0/foo..bar.txt",  # UB-195a
        "/etc/passwd",
        "/tmp/sandboxes/run1/out.txt",
    ]:
        ops.append({"op": "resource_guard", "path": p, "roots": roots})

    # 3. workload_admission (all 5 checks + UB-195b zero/negative)
    ops.append({"op": "workload_admit", "user_id": "u1", "agent_count": 6})
    ops.append({"op": "workload_admit", "user_id": "u1", "agent_count": 2, "parallelism": 11})
    ops.append({"op": "workload_admit", "user_id": "u1", "prompt_text": "a" * 400, "max_prompt_tokens": 50})
    ops.append({"op": "workload_admit", "user_id": "u1", "retry_count": 4})
    ops.append({"op": "workload_admit", "user_id": "u1", "queue_depth": 51})
    ops.append({"op": "workload_admit", "user_id": "u1", "agent_count": 0, "parallelism": -1})  # UB-195b
    ops.append({"op": "workload_admit", "user_id": "u1", "agent_count": 3, "parallelism": 4, "prompt_text": "hello"})

    # 4. governance_policy (allowlist, denylist, traversal, UB-195c skills/.env & skills/foo..bar.py)
    for p in [
        "",
        "skills/my_skill.py",
        "./backend/brain/prompts/v1.txt",
        "backend/core/security/ws_auth.py",
        ".env",
        "skills/.env",  # UB-195c
        "skills/foo..bar.py",  # UB-195c
        "../etc/passwd",
        "skills/../core/security/x.py",
        "api/routes/chat.py",
    ]:
        ops.append({"op": "governance_target", "path": p})

    # 5. api_key_limiter (extract_api_key + _fallback_allow UB-195d)
    for xk, auth in [
        ("sk-1", "Bearer tok"),
        (None, "Bearer  my-token  "),
        (None, "bearer   "),
        (None, "Basic abc"),
        (None, None),
    ]:
        ops.append({"op": "extract_api_key", "x_api_key": xk, "authorization": auth})
    ops.append({"op": "ak_reset"})
    ops.append({"op": "ak_allow", "hash": "deadbeef123456789999", "max_requests": 2, "now": 100.0})
    ops.append({"op": "ak_allow", "hash": "deadbeef123456789999", "max_requests": 2, "now": 110.0})
    ops.append({"op": "ak_allow", "hash": "deadbeef123456789999", "max_requests": 2, "now": 120.0})  # UB-195d
    ops.append({"op": "ak_allow", "hash": "deadbeef123456789999", "max_requests": 2, "now": 161.0})

    # 6. rate_limiter Redis unavailable fail-closed vs fail-open
    for env in ["production", "staging", "development", "local"]:
        ops.append({"op": "rate_limiter_unavailable", "env": env, "limit": 10})

    # 7. ip_blocklist_manager (UB-195e release_ip bug + redis_down fail-open)
    ops.append({"op": "ip_reset", "configured": True, "redis_down": False})
    ops.append({"op": "ip_block", "ip": "10.0.0.1", "reason": "brute_force"})
    ops.append({"op": "ip_release", "ip": "10.0.0.1"})  # UB-195e: blocked remains True!
    ops.append({"op": "ip_reset", "configured": True, "redis_down": True})
    ops.append({"op": "ip_block", "ip": "10.0.0.2", "reason": "abuse"})

    # 8. ws_auth (query token, cookie fallback, first-msg auth, non-dict msg, admin role + UB-195f)
    ws_cases = [
        {"query_token": "jwt1", "verify_ok": True, "verified_role": "user", "require_admin": False},
        {"query_token": None, "cookie_token": "cjwt", "verify_ok": True, "verified_role": "admin", "require_admin": True},
        {"query_token": None, "cookie_token": None, "msg_is_dict": True, "msg_type": "auth", "msg_token": "mjwt", "verify_ok": True, "verified_role": "user"},
        {"query_token": None, "cookie_token": None, "msg_is_dict": True, "msg_type": "ping", "msg_token": "mjwt"},
        {"query_token": None, "cookie_token": None, "msg_is_dict": False},
        {"query_token": "bad", "verify_ok": False},
        {"query_token": "jwt2", "verify_ok": True, "verified_role": "user", "require_admin": True},
        {"query_token": "jwt3", "verify_ok": True, "verified_role": " admin ", "require_admin": True},  # UB-195f
    ]
    for wc in ws_cases:
        ops.append({"op": "ws_auth", **wc})

    OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

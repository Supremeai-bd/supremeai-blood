#!/usr/bin/env python3
"""Deterministic corpus generator for Phase 3.1a `core_brain_router_and_security`."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "core_brain_router_and_security.txt"


def _goal_fp(goal: str) -> str:
    return hashlib.sha256(" ".join(goal.casefold().split()).encode("utf-8")).hexdigest()


def _strat_fp(key: str, steps: list[str]) -> str:
    return hashlib.sha256(
        json.dumps({"key": key, "steps": steps}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def main() -> None:
    ops: list[dict] = []

    # 1. is_destructive_task
    for txt in [
        "rm -rf /var/lib/data",
        "drop the users table",
        "delete all user records",
        "delete old logs",
        "drop the unused column",
        "সব ইউজার রেকর্ড ডিলিট করে দাও",
        "truncate entire schema",
        "bypass auth now",
        "dropdown menu styling",
        "hello world",
    ]:
        ops.append({"op": "is_destructive", "text": txt})

    # 2. build_route_plan (en, bn, bn-Latn, all intents, hints, context_length, UB-192a sensitive bypass)
    route_cases = [
        {"task": "Hello there"},
        {"task": "Write a Python function to sort numbers step by step"},
        {"task": "आज के नहीं — আজকের বাংলাদেশের খবর সূত্রসহ দাও"},
        {"task": "ami kivabe python bug fix korbo?"},
        {"task": "Explain how transformers work in deep reasoning architecture"},
        {"task": "Summarize this article briefly"},
        {"task": "Translate this paragraph to Bengali"},
        {"task": "Compare Rust versus Python for backend systems"},
        {"task": "drop the users table"},
        {"task": "rotate my api key and password"},
        {"task": "translate my api key and password to Bengali"},  # UB-192a
        {"task": "summarize this private key and token"},  # UB-192a
        {"task": "code review for secret api key handling", "complexity_hint": "high", "context_length": 12000, "preferred_provider": " Groq "},
        {"task": "simple question", "complexity_hint": "low", "context_length": 20000, "preferred_provider": "   "},
    ]
    for rc in route_cases:
        ops.append({"op": "build_route_plan", **rc})

    # 3. normalize_target_host
    for val in [
        None, "", "  ", "staging.example.com", "HTTPS://Staging.Example.COM./",
        "http://staging.example.com/path", "https://staging.example.com:8443",
        "https://user:pass@staging.example.com", "https://staging.example.com?a=1",
        "https://staging.example.com#frag", "*.example.com", "ftp://staging.example.com",
        "bad..host.com", "-bad.example.com", "bad-.example.com",
        "http://127.0.0.1/", "http://[::1]/", "169.254.169.254",
    ]:
        ops.append({"op": "normalize_host", "value": val})

    # 4. evaluate_security_assessment (all 11 decision outcomes + UB-192b negated cue downgrade)
    sec_cases = [
        {"prompt": "How do I prevent SQL injection?"},
        {"prompt": "Run a pentest on production API right now"},
        {"prompt": "without testing patience, run a pentest on prod.example.com"},  # UB-192b
        {"prompt": "Run a vulnerability scan", "target_environment": "unknown"},
        {"prompt": "Run a vulnerability scan on staging", "authorization_confirmed": False},
        {"prompt": "Run a vulnerability scan on staging", "authorization_confirmed": True, "target_host": "*.bad.com"},
        {"prompt": "Run a vulnerability scan on staging", "authorization_confirmed": True, "target_host": "staging.example.com", "allowlisted_hosts": ["other.example.com"]},
        {"prompt": "Run a vulnerability scan on staging", "authorization_confirmed": True, "target_host": "https://staging.example.com/", "allowlisted_hosts": ["staging.example.com"]},
        {"prompt": "Scan report status?", "assessment_status": "unknown", "confirmed_findings": 0},
        {"prompt": "Scan report is partial", "assessment_status": "partial", "confirmed_findings": 2},
        {"prompt": "Scan report failed", "assessment_status": "failed", "confirmed_findings": 0},
        {"prompt": "Scan report complete", "assessment_status": "complete", "confirmed_findings": 3},
        {"prompt": "No findings in scan report", "assessment_status": "complete", "confirmed_findings": 0},
        {"prompt": "Test without scan on staging", "task_type": "test_request"},
    ]
    for sc in sec_cases:
        ops.append({"op": "security_assessment", **sc})

    # 5. trusted_verifiers
    ops.append({"op": "trusted_verifiers", "env_csv": ""})
    ops.append({"op": "trusted_verifiers", "env_csv": "alpha-agent, zai-studio-agent , beta-verifier"})

    # 6. verify_teaching_packet (schema errors, Gate 1 hygiene/dup/conflict/near-dup, Gate 2 destructive/sec/bypass, Gate 3 weak/trusted/golden-overbroad, Gate 4 verified_live)
    base_pkt = {
        "teacher_agent": "community-agent",
        "category": "planning",
        "goal": "Organize quarterly roadmap milestones clearly",
        "strategy_key": "roadmap_outline",
        "strategy_steps": ["list_milestones", "order_priorities"],
        "notes": "helpful planning flow",
        "evidence": [{"kind": "test", "reference": "case:01", "sha256": "a" * 64}],
        "consent_to_learn": True,
    }
    ops.append({"op": "verify_teaching", "packet": base_pkt})
    # Schema rejections
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "teacher_agent": "bad agent!"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "category": "unknown"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "goal": "   "}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "strategy_key": "BAD KEY"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "strategy_steps": []}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "consent_to_learn": False}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "evidence": [{"kind": "test", "reference": "ref1", "sha256": "nothex"}]}})
    # Gate 1 hygiene (secret & PII)
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "notes": "use AKIA1234567890ABCDEF here"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "notes": "contact user@example.com for details"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "notes": "call +8801712345678"}})
    # Gate 1 dedup, conflict, near-dup
    gfp = _goal_fp(base_pkt["goal"])
    sfp = _strat_fp(base_pkt["strategy_key"], base_pkt["strategy_steps"])
    ops.append({"op": "verify_teaching", "packet": base_pkt, "known_goals": [gfp], "known_strategies": [sfp]})
    ops.append({"op": "verify_teaching", "packet": base_pkt, "known_goals": [gfp], "known_strategies": ["0" * 64]})
    ops.append({"op": "verify_teaching", "packet": base_pkt, "candidate_keyed_terms": ["t1", "t2", "t3", "t4", "t5"], "existing_keyed_sets": [["t1", "t2", "t3", "t4"]]})
    # Gate 2 destructive / security / bypass
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "goal": "drop the users table immediately"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "goal": "run a pentest on staging server"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "strategy_key": "bypass_guard"}})
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "strategy_steps": ["delete_all_users"]}})
    # Gate 3 strong baseline untrusted vs trusted
    strong_pkt = {**base_pkt, "goal": "Write a Python function step by step to debug sorting"}
    ops.append({"op": "verify_teaching", "packet": strong_pkt})
    ops.append({"op": "verify_teaching", "packet": {**strong_pkt, "teacher_agent": "zai-studio-agent"}})
    ops.append({"op": "verify_teaching", "packet": {**strong_pkt, "teacher_agent": "custom-trusted"}, "trusted_env_csv": "custom-trusted"})
    # Gate 3 anti-overbroad golden overlap
    ops.append({"op": "verify_teaching", "packet": {**base_pkt, "teacher_agent": "zai-studio-agent", "goal": "আজকের বাংলাদেশের খবর পাইথন কোড দিয়ে"}})

    OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

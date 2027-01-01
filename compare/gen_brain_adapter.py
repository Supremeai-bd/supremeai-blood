#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M42 brain_adapter parity suite."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "brain_adapter.txt"


def main() -> None:
    cases: list[dict] = [
        # adapter_enabled
        {"op": "adapter_enabled", "flag": "", "url": "https://brain.local"},
        {"op": "adapter_enabled", "flag": "1", "url": ""},
        {"op": "adapter_enabled", "flag": "true", "url": "https://brain.local"},
        {"op": "adapter_enabled", "flag": "YES", "url": " https://brain.local "},
        {"op": "adapter_enabled", "flag": "false", "url": "https://brain.local"},
        # experience_enabled
        {"op": "experience_enabled", "flag": "1", "url": "https://b", "token": "t"},
        {"op": "experience_enabled", "flag": "on", "url": "https://b", "token": "   "},
        {"op": "experience_enabled", "flag": "0", "url": "https://b", "token": "t"},
        # build_route_payload
        {"op": "build_route_payload", "task": "  Summarize Q4 earnings  ", "context_length": 4096},
        {"op": "build_route_payload", "task": "test", "context_length": -50, "planner_mode": "shadow"},
        {"op": "build_route_payload", "task": "test", "context_length": 9999999, "planner_mode": "unknown_mode"},
        {"op": "build_route_payload", "task": "test", "context_length": "bad"},
        {
            "op": "build_route_payload",
            "task": "plan migration",
            "context_length": 1200,
            "planner_mode": "semantic_experience",
            "semantic_intent": {
                "goal": "migrate db",
                "language": "en",
                "confidence": 0.92,
                "needs_web": False,
                "evil_injected_key": "drop_me",
                "preferred_capabilities": ["sql", "   ", "backup", "x" * 110],
            },
        },
        {
            "op": "build_route_payload",
            "task": "only unknown keys",
            "context_length": 0,
            "semantic_intent": {"unknown1": 1, "unknown2": 2},
        },
        # format_advisory_block
        {"op": "format_advisory_block", "decision": None},
        {"op": "format_advisory_block", "decision": {"decision_id": "d0"}},
        {
            "op": "format_advisory_block",
            "decision": {
                "decision_id": "550e8400-e29b-41d4-a716-446655440000",
                "tier": "fast",
                "plan": {
                    "intent": "research",
                    "complexity": "medium",
                    "security_boundary": "R0",
                    "requires_confirmation": False,
                    "needs_web": True,
                    "freshness": "recent",
                    "strategy": {"steps": ["search", "verify", "summarize"]},
                    "dynamic_plan": {"action": "web_search"},
                    "budget": {"max_tokens": 500},
                },
            },
        },
        {
            "op": "format_advisory_block",
            "decision": {
                "decision_id": "d-shadow",
                "tier": "balanced",
                "plan": {"intent": "qa"},
                "planner_comparison": {
                    "agree": False,
                    "differences": ["tier", "needs_web"],
                    "semantic": {"classifier": "onnx-v2", "classification_score": True, "abstain": False},  # UB-168c
                },
            },
        },
        {
            "op": "format_advisory_block",
            "decision": {
                "decision_id": "d-huge",
                "tier": "deep",
                "plan": {
                    "intent": "x" * 150,
                    "strategy": {"steps": ["s" * 80] * 10},
                    "dynamic_plan": {"blob": "y" * 2000},  # UB-168a truncation
                },
            },
        },
        # valid_decision_id
        {"op": "valid_decision_id", "value": "550e8400-e29b-41d4-a716-446655440000"},
        {"op": "valid_decision_id", "value": "550E8400E29B41D4A716446655440000"},
        {"op": "valid_decision_id", "value": "{550e8400-e29b-41d4-a716-446655440000}"},
        {"op": "valid_decision_id", "value": "urn:uuid:550e8400-e29b-41d4-a716-446655440000"},
        {"op": "valid_decision_id", "value": "URN:UUID:550e8400-e29b-41d4-a716-446655440000"},
        {"op": "valid_decision_id", "value": "not-a-uuid"},
        {"op": "valid_decision_id", "value": None},
        # valid_tenant_id
        {"op": "valid_tenant_id", "value": "tenant_01:prod-a"},
        {"op": "valid_tenant_id", "value": "A"},
        {"op": "valid_tenant_id", "value": "-bad"},
        {"op": "valid_tenant_id", "value": "a" * 65},
        {"op": "valid_tenant_id", "value": "has space"},
        {"op": "valid_tenant_id", "value": ""},
        # build_experience_payload
        {
            "op": "build_experience_payload",
            "task": "  Analyze server latency spikes  ",
            "decision_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-1",
            "outcome": "partial",
            "strategy_key": "chat:grounded",
            "strategy_steps": ["search", "  ", "read", "cite"],
        },
        {
            "op": "build_experience_payload",
            "task": "failed job",
            "decision_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-1",
            "outcome": "crashed",  # UB-168b
            "strategy_key": "   ",
            "strategy_steps": ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10"],
        },
        # should_record_chat_experience
        {"op": "should_record_chat_experience", "flag": "1", "url": "https://b", "token": "t", "wants_stream": False, "messages": [{"role": "user", "content": "Explain quantum error correction"}], "response_body": {"choices": [{"message": {"content": "ok"}}]}},
        {"op": "should_record_chat_experience", "flag": "1", "url": "https://b", "token": "t", "wants_stream": True, "messages": [{"role": "user", "content": "Explain quantum error correction"}], "response_body": {"choices": [{"message": {"content": "ok"}}]}},
        {"op": "should_record_chat_experience", "flag": "1", "url": "https://b", "token": "t", "wants_stream": False, "messages": [{"role": "user", "content": "hi there"}], "response_body": {"choices": [{"message": {"content": "ok"}}]}},
        {"op": "should_record_chat_experience", "flag": "0", "url": "https://b", "token": "t", "wants_stream": False, "messages": [{"role": "user", "content": "Explain quantum error correction"}], "response_body": {"choices": [{"message": {"content": "ok"}}]}},
        {"op": "should_record_chat_experience", "flag": "1", "url": "https://b", "token": "t", "wants_stream": False, "messages": [{"role": "user", "content": "Explain quantum error correction"}], "response_body": {"choices": []}},
        # build_verification_report + attach_verification_label
        {"op": "build_verification_report", "receipts_summary": None},
        {"op": "build_verification_report", "receipts_summary": {"status": "completed"}},
        {"op": "build_verification_report", "receipts_summary": {"status": "s" * 50}},
        {"op": "attach_verification_label", "wants_stream": False, "messages": [{"role": "user", "content": "Write a comprehensive migration plan"}], "response_body": {"choices": [{"message": {"content": "ok"}}], "capability_receipts": {"status": "completed"}}},
        {"op": "attach_verification_label", "wants_stream": False, "messages": [{"role": "user", "content": "hello"}], "response_body": {"choices": [{"message": {"content": "ok"}}]}},
        {"op": "attach_verification_label", "wants_stream": True, "messages": [{"role": "user", "content": "Write a comprehensive migration plan"}], "response_body": {"choices": [{"message": {"content": "ok"}}]}},
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generate deterministic parity corpus for C1c core_governance."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "core_governance.txt"

ops: list[dict] = []

# 1. policy_engine default rules + all UBs
ops.append({"op": "eval_policy", "agent_role": "auditor", "provider": "anthropic_tools", "task_type": "review", "cost_per_call_usd": 0.01, "health_status": "healthy"})
ops.append({"op": "eval_policy", "agent_role": "auditor", "provider": "groq", "task_type": "review", "cost_per_call_usd": 0.01, "health_status": "unhealthy"})
ops.append({"op": "eval_policy", "agent_role": "auditor", "provider": "groq", "task_type": "review", "cost_per_call_usd": 0.01, "health_status": "degraded"})
ops.append({"op": "eval_policy", "agent_role": "coder", "provider": "groq", "task_type": "code", "cost_per_call_usd": 0.04, "health_status": "healthy"})
ops.append({"op": "eval_policy", "agent_role": "coder", "provider": "groq", "task_type": "code", "cost_per_call_usd": 0.08, "health_status": "healthy"})  # UB: coder $0.10 overridden by default $0.05!
ops.append({"op": "eval_policy", "agent_role": "coder", "provider": "groq", "task_type": "constitutional_change", "cost_per_call_usd": 0.01, "health_status": "healthy", "security_clearance": "high"})  # UB: security_clearance ignored!
# UB: DENY rule without providers/require_health_status never denies!
ops.append({
    "op": "eval_policy", "agent_role": "ci", "provider": "groq", "task_type": "deploy",
    "cost_per_call_usd": 0.0, "health_status": "healthy",
    "rules": [
        {"rule_id": "deny-ci", "name": "Deny CI", "scope": "agent", "action": "deny", "agent_roles": ["ci"], "priority": 1, "enabled": True},
        {"rule_id": "disabled-deny", "name": "Off", "scope": "provider", "action": "deny", "providers": ["groq"], "priority": 2, "enabled": False},
    ],
})

# 2. routing_tiers
for act, app in [
    ("latency_weight_adjustment", ""),
    ("model_selection", ""),
    ("constitutional_change", ""),
    ("constitutional_change", "apr-42"),
    ("unknown_future_action", ""),
]:
    ops.append({"op": "routing_decision", "action": act, "reason": "test", "approval_id": app})
for res in ["allow", "deny", "pending_approval"]:
    ops.append({"op": "is_blocked_result", "result": res})  # UB: deny -> blocked=False!

# 3. eu_ai_act
for desc in [
    "",
    "Citizen social scoring chatbot for recruitment",
    "Subliminal manipulative ad optimizer",
    "Automated recruitment screening of job applicants",
    "Customer support chatbot assistant",
    "AI-generated image tool",
    "Simple spam filter for email",
]:
    ops.append({"op": "eu_classify", "desc": desc})

for tier, turn, rep in [
    ("prohibited", 0.0, True),
    ("prohibited", 0.0, False),
    ("prohibited", 100.0, False),
    ("prohibited", 1_000_000_000.0, True),
    ("high", 100_000_000.0, False),
    ("limited", 2_000_000_000.0, True),
    ("minimal", -500.0, True),
]:
    ops.append({"op": "eu_penalty", "tier": tier, "turnover": turn, "is_repeated": rep})

ops.append({"op": "eu_doc_gap", "docs": []})
ops.append({"op": "eu_doc_gap", "docs": ["Data governance plan", "Accuracy metrics report", "Logging design"]})  # UB: colon probes miss Data/Metrics!
ops.append({"op": "eu_doc_gap", "docs": [
    "General description", "Instructions for use", "Design, architecture", "Data: sources",
    "Metrics: accuracy", "Human oversight", "Logging", "Post-market monitoring",
    "Conformity assessment", "Changes since v1",
]})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

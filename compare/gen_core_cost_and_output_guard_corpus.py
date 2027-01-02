#!/usr/bin/env python3
"""Generate deterministic parity corpus for C1d core_cost_and_output_guard."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "core_cost_and_output_guard.txt"

ops: list[dict] = []

# 1. check_budget
ops.append({"op": "check_budget", "has_db": False, "estimated": 999.0})
ops.append({"op": "check_budget", "has_db": True, "doc_exists": False, "estimated": 0.1})
ops.append({"op": "check_budget", "has_db": True, "doc_exists": True, "monthly_limit": 10.0, "spent": 9.5, "estimated": 0.6})
ops.append({"op": "check_budget", "has_db": True, "doc_exists": True, "monthly_limit": 10.0, "spent": 9.5, "estimated": 0.5})
ops.append({"op": "check_budget", "has_db": True, "db_raises": True, "estimated": 0.1})

# 2. validate_budget
ops.append({"op": "validate_budget", "tier": "free", "redis_raises": True, "spent": 100.0})
ops.append({"op": "validate_budget", "tier": "unknown", "redis_raises": True, "spent": 100.0})
ops.append({"op": "validate_budget", "tier": "economy", "redis_raises": True, "spent": 0.0})
ops.append({"op": "validate_budget", "tier": "economy", "redis_raises": False, "spent": 0.18})
ops.append({"op": "validate_budget", "tier": "economy", "redis_raises": False, "spent": 0.19})
ops.append({"op": "validate_budget", "tier": "economy", "redis_raises": False, "spent": 0.20})
ops.append({"op": "validate_budget", "tier": "premium", "redis_raises": False, "spent": 4.50})
ops.append({"op": "validate_budget", "tier": "premium", "redis_raises": False, "spent": 4.51})

# 3. unattributed_budget
ops.append({"op": "unattributed_budget", "cap": 0.0, "get_raises": True, "estimated": 5.0})
ops.append({"op": "unattributed_budget", "cap": 1.0, "get_raises": True, "estimated": 0.1})
ops.append({"op": "unattributed_budget", "cap": 1.0, "spent": 0.9, "estimated": 0.2})
ops.append({"op": "unattributed_budget", "cap": 1.0, "incr_raises": True, "spent": 0.5, "estimated": 0.1})
ops.append({"op": "unattributed_budget", "cap": 1.0, "spent": 0.5, "estimated": 0.5})

# 4. consensus
ops.append({"op": "consensus", "kimi": "", "deepseek": "", "gpt": ""})
ops.append({"op": "consensus", "kimi": "a\nb", "deepseek": "c", "gpt": "d"})
ops.append({"op": "consensus", "kimi": "x\ny", "deepseek": "", "claude": "x\ny", "gpt": "x\ny"})
ops.append({"op": "consensus", "kimi": "a\nb\nc\nd\ne", "deepseek": "a\nb\nc\nd\nf", "gpt": "a\nb\nc\nd\ng"})  # UB: 4/3 = 1.333!

# 5. score & human_review & validate_output
ops.append({"op": "score", "output": "clean answer", "patterns": ["bad/repo"], "ai_reliability": 0.9, "external_score": 1.0})
ops.append({"op": "score", "output": "uses BAD/REPO path", "patterns": ["bad/repo"], "ai_reliability": 0.9, "external_score": 1.0})
ops.append({"op": "score", "output": "clean", "patterns": [], "ai_reliability": 0.4, "external_score": 1.0})
ops.append({"op": "human_review", "output_type": "python_code", "overall": 0.99})
ops.append({"op": "human_review", "output_type": "text", "overall": 0.65})
ops.append({"op": "human_review", "output_type": "text", "overall": 0.85})  # UB: no ai_reliability key -> defaults 1.0!
ops.append({"op": "human_review", "output_type": "text", "overall": 0.85, "ai_reliability": 0.4})
ops.append({"op": "validate_output", "output": "clean text", "patterns": ["p0", "p1"], "threshold": 0.7})
ops.append({"op": "validate_output", "output": "contains P1 only", "patterns": ["p0", "p1"], "threshold": 0.7})  # UB: cites p0!

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

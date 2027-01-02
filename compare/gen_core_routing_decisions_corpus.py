#!/usr/bin/env python3
"""Deterministic corpus generator for Phase 3.5 `core_routing_decisions`."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "core_routing_decisions.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. decision_engine.classify_task (incl. UB-196a step0 & UB-196b README)
    for title, paths in [
        ("Update auth middleware", ["apps/core/auth/jwt.py"]),
        ("Fix step0 onboarding wizard", ["apps/web/wizard.tsx"]),  # UB-196a
        ("Docs update", ["docs/guide.md", "notes.txt"]),
        ("Update README", ["README"]),  # UB-196b
        ("Add unit tests", ["tests/test_router.py", "src/foo.test.ts"]),
        ("Build feature", ["apps/web/button.tsx", "tests/test_button.py"]),
        ("Empty paths", []),
    ]:
        ops.append({"op": "classify_task", "title": title, "scope_paths": paths})

    # 2. decision_engine.decide (sandbox_failed, risk_flags, error_rate, cache hit, UB-196c)
    ops.append({"op": "decide_reset", "min_confidence": 0.6})
    ops.append({"op": "decide", "cache_key": "k1", "sandbox_passed": False, "recent_error_rate": 0.0, "risk_flags": []})
    ops.append({"op": "decide", "cache_key": "k1", "sandbox_passed": False, "recent_error_rate": 0.0, "risk_flags": []})
    ops.append({"op": "decide", "cache_key": "k2", "sandbox_passed": True, "recent_error_rate": 0.1, "risk_flags": ["pii"]})
    ops.append({"op": "decide", "cache_key": "k3", "sandbox_passed": True, "recent_error_rate": 0.5, "risk_flags": []})
    ops.append({"op": "decide", "cache_key": "k4", "sandbox_passed": True, "recent_error_rate": 0.2, "risk_flags": []})
    ops.append({"op": "decide", "cache_key": "k5", "sandbox_passed": True, "recent_error_rate": -0.5, "risk_flags": []})  # UB-196c

    # 3. intent_router v1 (all 6 actions + chat fallback + language/deploy/video/settings extractors)
    for p in [
        "hello how are you today?",
        "Write a Python function to sort numbers",
        "Build a C++ algorithm",
        "Please trim and merge this video clip",
        "Edit the video timeline",
        "Deploy this app to firebase",
        "Publish release to vercel",
        "Ship it now",
        "Change theme and temperature in settings",
        "Research and summarize quantum computing",
        "Open IDE and start coding",
    ]:
        ops.append({"op": "intent_v1", "prompt": p})

    # 4. intent_router_v2 _route_regex (Bengali/Banglish editor & research, quoted/negated editor dekhao, UB-196d)
    for p in [
        "ide kholo!",
        "আইডিই খোলো।",
        "current situation of Bangladesh?",
        "বাংলাদেশের বর্তমান পরিস্থিতি?",
        "do not check current situation of Bangladesh",
        "do not editor dekhao",
        "say 'editor dekhao' please",
        "do not deploy to production",  # UB-196d
        "hello friend",
    ]:
        ops.append({"op": "intent_v2_regex", "prompt": p})

    # 5. task_router lifecycle + UB-196e (_claim_specific bypass + strict > expiry)
    ops.append({"op": "tr_reset", "lease_seconds": 60, "max_active_per_node": 1})
    ops.append({"op": "tr_submit", "task_id": "bad1", "task_type": "invalid", "title": "x", "now": 100.0})
    ops.append({"op": "tr_submit", "task_id": "bad2", "task_type": "bash", "target_role": "hacker", "title": "x", "now": 100.0})
    ops.append({"op": "tr_submit", "task_id": "t1", "task_type": "bash", "title": "low prio", "priority": 5, "max_attempts": 2, "now": 100.0})
    ops.append({"op": "tr_submit", "task_id": "t2", "task_type": "pytest", "title": "high prio", "priority": 1, "required_capabilities": ["gpu"], "target_role": "coder", "max_attempts": 2, "now": 101.0})
    ops.append({"op": "tr_claim", "node_id": "n1", "role": "coder", "capabilities": [], "now": 102.0})  # skips t2 (no gpu), claims t1
    ops.append({"op": "tr_claim", "node_id": "n1", "role": "coder", "capabilities": ["gpu"], "now": 103.0})  # blocked by max_active_per_node=1
    ops.append({"op": "tr_claim_specific", "task_id": "t2", "node_id": "n1", "lease_seconds": 50, "now": 104.0})  # UB-196e bypass!
    ops.append({"op": "tr_stats", "now": 154.0})  # UB-196e strict > : t2 expires at 154.0 -> still leased!
    ops.append({"op": "tr_stats", "now": 154.1})  # t2 reaped -> back to pending!
    ops.append({"op": "tr_renew", "task_id": "t1", "node_id": "n1", "lease_seconds": 60, "now": 155.0})
    ops.append({"op": "tr_complete", "task_id": "t1", "node_id": "n2", "now": 156.0})  # wrong node
    ops.append({"op": "tr_complete", "task_id": "t1", "node_id": "n1", "now": 156.0})  # done
    ops.append({"op": "tr_cancel", "task_id": "t1"})  # already terminal
    ops.append({"op": "tr_claim", "node_id": "n2", "role": "coder", "capabilities": ["gpu"], "now": 157.0})  # claims t2 (attempt 2/2)
    ops.append({"op": "tr_fail", "task_id": "t2", "node_id": "n2", "error": "oom", "now": 158.0})  # attempts == max_attempts -> failed!
    ops.append({"op": "tr_submit", "task_id": "t3", "task_type": "custom", "title": "cancel me", "now": 159.0})
    ops.append({"op": "tr_cancel", "task_id": "t3"})
    ops.append({"op": "tr_stats", "now": 160.0})

    # 6. dag_planner (diamond, missing dep, cycle)
    ops.append({"op": "dag_plan", "nodes": [
        {"id": "a", "deps": []},
        {"id": "b", "deps": ["a"]},
        {"id": "c", "deps": ["a"]},
        {"id": "d", "deps": ["b", "c"]},
    ]})
    ops.append({"op": "dag_plan", "nodes": [
        {"id": "a", "deps": ["missing"]},
    ]})
    ops.append({"op": "dag_plan", "nodes": [
        {"id": "x", "deps": ["y"]},
        {"id": "y", "deps": ["x"]},
    ]})

    # 7. ai_routing (all 6 SSOT tasks + fail-closed unknown task)
    for t in ["general", "coding", "fast", "vision", "research", "summarize", "nonexistent_task"]:
        ops.append({"op": "ai_route", "task": t})

    OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

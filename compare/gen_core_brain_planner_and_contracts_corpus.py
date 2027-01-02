#!/usr/bin/env python3
"""Deterministic corpus generator for Phase 3.1b `core_brain_planner_and_contracts`."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "core_brain_planner_and_contracts.txt"


def main() -> None:
    ops: list[dict] = []
    snap = "a" * 64

    # 1. catalog_binding & build_capability_discovery (incl. UB-193a rev=0)
    ops.append({"op": "catalog_binding", "tenant_id": None, "catalog_revision": None, "snapshot_id": None, "capabilities": []})
    ops.append({"op": "catalog_binding", "tenant_id": None, "catalog_revision": 1, "snapshot_id": snap, "capabilities": []})
    ops.append({"op": "catalog_binding", "tenant_id": "t-1", "catalog_revision": 1, "snapshot_id": None, "capabilities": []})
    ops.append({"op": "catalog_binding", "tenant_id": "t-1", "catalog_revision": 0, "snapshot_id": None, "capabilities": []})  # UB-193a
    ops.append({"op": "catalog_binding", "tenant_id": "t-1", "catalog_revision": None, "snapshot_id": None, "capabilities": ["c1"]})
    ops.append({"op": "catalog_binding", "tenant_id": "t-1", "catalog_revision": 3, "snapshot_id": snap, "capabilities": []})
    ops.append({"op": "catalog_binding", "tenant_id": "t-1", "catalog_revision": 3, "snapshot_id": snap, "capabilities": ["c1", "c2"]})

    # 2. build_dynamic_plan
    caps = [
        {
            "name": "fetch_invoice", "domain": "billing", "risk": "read",
            "summary": "fetch invoice record", "description": "reads invoice document",
            "parameters": {"account_id": {"type": "string", "required": True, "description": "account"}},
            "outputs": {"invoice_id": {"type": "string", "required": True, "description": "id"}},
        },
        {
            "name": "summarize_invoice", "domain": "billing", "risk": "read",
            "summary": "summarize invoice totals", "description": "computes totals",
            "parameters": {"invoice_id": {"type": "string", "required": True, "description": "id"}},
            "outputs": {"report_md": {"type": "string", "required": True, "description": "markdown"}},
        },
        {
            "name": "void_invoice", "domain": "billing", "risk": "destructive",
            "summary": "void invoice record", "description": "deletes invoice permanently",
            "parameters": {"invoice_id": {"type": "string", "required": True, "description": "id"}},
            "outputs": {},
        },
        {
            "name": "list_tickets", "domain": "support", "risk": "read",
            "summary": "list support tickets", "description": "fetches open tickets",
            "parameters": {}, "outputs": {},
        },
    ]
    bud = {"max_steps": 3, "max_tool_calls": 3, "deadline_ms": 15000}
    ops.append({"op": "build_dynamic_plan", "goal": "fetch and summarize invoice totals", "capabilities": caps, "budget": bud})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch and void invoice record", "capabilities": caps, "budget": bud})  # UB-193b
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "security_boundary": "destructive"})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "requires_confirmation": True})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "previous_attempts": [{"capability_name": "fetch_invoice", "outcome": "success"}]})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "previous_attempts": [{"capability_name": "fetch_invoice", "outcome": "partial"}], "clarification_provided": False})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "previous_attempts": [{"capability_name": "fetch_invoice", "outcome": "partial"}], "clarification_provided": True})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "previous_attempts": [{"capability_name": "fetch_invoice", "outcome": "failure"}, {"capability_name": "summarize_invoice", "outcome": "failure"}]})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "previous_attempts": [{"capability_name": "removed_cap", "outcome": "failure"}, {"capability_name": "removed_cap", "outcome": "failure"}]})  # UB-193b
    ops.append({"op": "build_dynamic_plan", "goal": "unrelated astrophysics question", "capabilities": caps, "budget": bud})
    ops.append({"op": "build_dynamic_plan", "goal": "unrelated astrophysics question", "capabilities": caps, "budget": bud, "previous_attempts": [{"capability_name": "list_tickets", "outcome": "failure"}]})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch invoice", "capabilities": caps, "budget": bud, "remaining_budget": {"max_steps": 1, "max_tool_calls": 0, "deadline_ms": 5000}})
    ops.append({"op": "build_dynamic_plan", "goal": "fetch and summarize invoice", "capabilities": caps, "budget": bud, "remaining_budget": {"max_steps": 1, "max_tool_calls": 2, "deadline_ms": 10000}})

    # 3. golden_goal_contract cases (valid pass, mismatch fail, validation errors)
    gc_cases = [
        {"id": "gc-en-1", "task": "Build a staging plan", "input": {"previous_attempts": [{"outcome": "partial"}]}, "expect": {"uncertainty_status": "needs_clarification", "language": "en", "criteria_source": "not_supplied"}, "rationale": "partial without clarification"},
        {"id": "gc-bn-1", "task": "ডাটাবেস ব্যাকআপ পরিকল্পনা করো", "input": {"clarification": "শুধু স্টেজিং", "previous_attempts": [{"outcome": "partial"}], "acceptance_criteria": ["verified"]}, "expect": {"uncertainty_status": "clarified", "language": "bn", "criteria_source": "caller_supplied"}, "rationale": "bn clarified round-trip"},
        {"id": "gc-bnl-1", "task": "ami kivabe backup korbo", "input": {}, "expect": {"uncertainty_status": "not_assessed", "language": "bn-Latn"}, "rationale": "bn-Latn clean"},
        {"id": "gc-mismatch", "task": "Hello world", "input": {}, "expect": {"uncertainty_status": "clarified", "language": "bn", "criteria_source": "caller_supplied"}, "rationale": "tests mismatch reporting"},
        {"id": "gc-bad-task", "task": "   ", "input": {}, "expect": {"uncertainty_status": "not_assessed"}, "rationale": "empty task"},
        {"id": "gc-bad-inkey", "task": "ok", "input": {"bogus": 1}, "expect": {"uncertainty_status": "not_assessed"}, "rationale": "unknown input key"},
        {"id": "gc-bad-clar", "task": "ok", "input": {"clarification": 123}, "expect": {"uncertainty_status": "not_assessed"}, "rationale": "bad clarification type"},
        {"id": "gc-bad-out", "task": "ok", "input": {"previous_attempts": [{"outcome": "weird"}]}, "expect": {"uncertainty_status": "not_assessed"}, "rationale": "bad outcome"},
        {"id": "gc-bad-expkey", "task": "ok", "input": {}, "expect": {"uncertainty_status": "not_assessed", "extra": "x"}, "rationale": "bad expect key"},
        {"id": "gc-bad-status", "task": "ok", "input": {}, "expect": {"uncertainty_status": "unknown"}, "rationale": "bad status"},
        {"id": "gc-bad-lang", "task": "ok", "input": {}, "expect": {"uncertainty_status": "not_assessed", "language": "fr"}, "rationale": "bad language"},
        {"id": "gc-bad-cs", "task": "ok", "input": {}, "expect": {"uncertainty_status": "not_assessed", "criteria_source": "auto"}, "rationale": "bad criteria_source"},
        {"id": "gc-bad-rat", "task": "ok", "input": {}, "expect": {"uncertainty_status": "not_assessed"}, "rationale": "   "},
    ]
    for c in gc_cases:
        ops.append({"op": "goal_contract_case", "case": c})

    OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

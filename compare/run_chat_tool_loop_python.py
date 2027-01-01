#!/usr/bin/env python3
"""Reference Python runner for M43 chat_tool_loop parity suite."""
from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_modules():
    for pkg in ("gateway", "gateway.service", "gateway.service.providers", "core", "core.agents", "core.agents.framework"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    # Minimal capability_receipts stub reproducing upstream make_receipt/evidence_digest shape
    cr = types.ModuleType("core.agents.framework.capability_receipts")
    cr.evidence_digest = lambda obj: "stub-digest"

    def make_receipt(name, status, executor="gateway", stage=None, detail=None, evidence=None):
        rec = {"capability": name, "status": status, "executor": executor}
        if stage is not None:
            rec["stage"] = stage
        if detail is not None:
            rec["detail"] = detail
        if evidence is not None:
            rec["evidence"] = evidence
        return rec

    cr.make_receipt = make_receipt
    cr.aggregate_status = lambda rs: "completed"
    sys.modules["core.agents.framework.capability_receipts"] = cr

    for name, rel, pkg in (
        ("gateway.service.ttl_cache", "service/ttl_cache.py", "gateway.service"),
        ("gateway.service.tool_schema_gate", "service/tool_schema_gate.py", "gateway.service"),
        ("gateway.service.web_grounding", "service/web_grounding.py", "gateway.service"),
        ("gateway.service.chat_tool_loop", "service/chat_tool_loop.py", "gateway.service"),
    ):
        spec = importlib.util.spec_from_file_location(name, GW / rel)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = pkg
        sys.modules[name] = mod
        spec.loader.exec_module(mod)

    return sys.modules["gateway.service.chat_tool_loop"]


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main() -> None:
    ctl = _load_modules()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "openai_tool_schemas":
            print(_dumps(ctl.openai_tool_schemas()))
            continue

        if op == "should_run_tool_loop":
            os.environ["SUPREMEAI_AUTO_TOOLS"] = req.get("auto_tools_env", "1")
            print(_dumps({"should_run": ctl.should_run_tool_loop(req.get("body", {}))}))
            continue

        if op == "extract_tool_calls":
            print(_dumps({"calls": ctl.extract_tool_calls(req.get("response_body", {}))}))
            continue

        if op == "truncate_json":
            print(_dumps(ctl._truncate_json(req.get("result", {}))))
            continue

        if op == "gate_tool_call":
            # Replace handlers temporarily so allowed calls succeed immediately without network
            orig_reg = dict(ctl._REGISTRY)
            ctl._REGISTRY["web_search"] = ctl.ToolSpec("web_search", "", orig_reg["web_search"].parameters, lambda **kw: {"ok": True})
            ctl._REGISTRY["open_url"] = ctl.ToolSpec("open_url", "", orig_reg["open_url"].parameters, lambda **kw: {"ok": True})
            try:
                payload, receipt = asyncio.run(
                    ctl._execute_tool_call_with_receipt(req.get("name", ""), req.get("arguments_json", ""))
                )
            finally:
                ctl._REGISTRY.clear()
                ctl._REGISTRY.update(orig_reg)
            allowed = receipt["status"] == "completed"
            err = "" if allowed else str(payload.get("error") or "")
            is_syntax = (not allowed) and receipt.get("detail") == "invalid tool arguments"
            if is_syntax:
                err = "invalid tool arguments:"
            print(_dumps({
                "allowed": allowed,
                "json_syntax_error": is_syntax,
                "error": err,
                "receipt_status": receipt["status"],
                "receipt_detail": receipt.get("detail") or "",
            }))
            continue

        if op == "completion_to_sse_chunks":
            print(_dumps(ctl.completion_to_sse_chunks(req.get("final_body", {}))))
            continue

        if op == "simulate_tool_loop":
            body = copy.deepcopy(req.get("body", {}))
            responses = req.get("upstream_responses", [])
            outcomes = list(req.get("tool_outcomes", []))
            outcome_idx = [0]
            resp_idx = [0]

            def _make_handler():
                def _h(**kw):
                    st = outcomes[outcome_idx[0]] if outcome_idx[0] < len(outcomes) else "completed"
                    outcome_idx[0] += 1
                    return {"error": "scripted_fail"} if st == "failed" else {"ok": True}
                return _h

            orig_reg = dict(ctl._REGISTRY)
            ctl._REGISTRY["web_search"] = ctl.ToolSpec("web_search", "", orig_reg["web_search"].parameters, _make_handler())
            ctl._REGISTRY["open_url"] = ctl.ToolSpec("open_url", "", orig_reg["open_url"].parameters, _make_handler())

            async def upstream_once(_b):
                r = responses[resp_idx[0]] if resp_idx[0] < len(responses) else {}
                resp_idx[0] += 1
                return r

            receipts = []
            try:
                _, info = asyncio.run(
                    ctl.run_server_tool_loop(
                        body,
                        upstream_once,
                        max_iterations=req.get("max_iterations", ctl.MAX_TOOL_ITERATIONS),
                        receipt_sink=receipts,
                    )
                )
            finally:
                ctl._REGISTRY.clear()
                ctl._REGISTRY.update(orig_reg)
            final_len = len(body["messages"]) if isinstance(body.get("messages"), list) else 0
            print(_dumps({
                "iterations": info["iterations"],
                "executed": info["executed"],
                "receipt_statuses": [r["status"] for r in receipts],
                "receipt_executors": [r["executor"] for r in receipts],
                "final_message_count": final_len,
                "server_side": info["server_side"],
            }))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

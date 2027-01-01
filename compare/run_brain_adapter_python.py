#!/usr/bin/env python3
"""Reference Python runner for M42 brain_adapter parity suite."""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_module():
    for pkg in ("gateway", "gateway.service"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    httpx_stub = types.ModuleType("httpx")
    sys.modules["httpx"] = httpx_stub

    spec = importlib.util.spec_from_file_location("gateway.service.brain_adapter", GW / "service" / "brain_adapter.py")
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "gateway.service"
    sys.modules["gateway.service.brain_adapter"] = mod
    spec.loader.exec_module(mod)
    return mod


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main() -> None:
    ba = _load_module()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "adapter_enabled":
            os.environ["BRAIN_ADAPTER_ENABLED"] = req.get("flag", "")
            os.environ["TINY_BRAIN_URL"] = req.get("url", "")
            print(_dumps({"enabled": ba.adapter_enabled()}))
            continue

        if op == "experience_enabled":
            os.environ["BRAIN_EXPERIENCE_ENABLED"] = req.get("flag", "")
            os.environ["TINY_BRAIN_URL"] = req.get("url", "")
            os.environ["BRAIN_EXPERIENCE_WRITE_TOKEN"] = req.get("token", "")
            print(_dumps({"enabled": ba.experience_enabled()}))
            continue

        if op == "build_route_payload":
            res = ba.build_route_payload(
                req.get("task"),
                req.get("context_length", 0),
                semantic_intent=req.get("semantic_intent"),
                planner_mode=req.get("planner_mode"),
            )
            print(_dumps(res))
            continue

        if op == "format_advisory_block":
            print(_dumps({"block": ba.format_advisory_block(req.get("decision"))}))
            continue

        if op == "valid_decision_id":
            print(_dumps({"uuid": ba.valid_decision_id(req.get("value"))}))
            continue

        if op == "valid_tenant_id":
            print(_dumps({"tenant_id": ba.valid_tenant_id(req.get("value"))}))
            continue

        if op == "build_experience_payload":
            res = ba.build_experience_payload(
                req.get("task", ""),
                decision_id=req.get("decision_id", ""),
                tenant_id=req.get("tenant_id", ""),
                outcome=req.get("outcome", "success"),
                strategy_key=req.get("strategy_key", ba.EXPERIENCE_STRATEGY_KEY),
                strategy_steps=req.get("strategy_steps"),
            )
            print(_dumps(res))
            continue

        if op == "should_record_chat_experience":
            os.environ["BRAIN_EXPERIENCE_ENABLED"] = req.get("flag", "")
            os.environ["TINY_BRAIN_URL"] = req.get("url", "")
            os.environ["BRAIN_EXPERIENCE_WRITE_TOKEN"] = req.get("token", "")
            ok = ba.should_record_chat_experience(
                req.get("messages"),
                bool(req.get("wants_stream", False)),
                req.get("response_body"),
            )
            print(_dumps({"should_record": ok}))
            continue

        if op == "build_verification_report":
            print(_dumps(ba.build_verification_report(req.get("receipts_summary"))))
            continue

        if op == "attach_verification_label":
            body = copy.deepcopy(req.get("response_body"))
            attached = ba.attach_verification_label(
                req.get("messages"),
                bool(req.get("wants_stream", False)),
                body,
            )
            out = {"attached": attached}
            if attached and isinstance(body, dict) and "verification" in body:
                out["verification"] = body["verification"]
            print(_dumps(out))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

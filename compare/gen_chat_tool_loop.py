#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M43 chat_tool_loop parity suite."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "chat_tool_loop.txt"


def main() -> None:
    tc_search = {"id": "call_1", "type": "function", "function": {"name": "web_search", "arguments": '{"query":"Bangladesh economy 2026","max_results":3}'}}
    tc_url = {"id": "call_2", "type": "function", "function": {"name": "open_url", "arguments": '{"url":"https://example.com"}'}}
    tc_bad_name = {"id": "call_3", "type": "function", "function": {"name": "delete_db", "arguments": "{}"}}
    tc_bad_args = {"id": "call_4", "type": "function", "function": {"name": "web_search", "arguments": '{"query":"hi","max_results":99}'}}
    tc_malformed = {"id": "", "type": "function", "function": {"name": "web_search", "arguments": "{}"}}

    cases: list[dict] = [
        {"op": "openai_tool_schemas"},
        # should_run_tool_loop
        {"op": "should_run_tool_loop", "auto_tools_env": "1", "body": {"execute_tools": True, "messages": [{"role": "user", "content": "hi"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "0", "body": {"execute_tools": True, "messages": [{"role": "user", "content": "hi"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "0", "body": {"messages": [{"role": "user", "content": "Who invented the transistor?"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "1", "body": {"messages": [{"role": "user", "content": "Who invented the transistor?"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "1", "body": {"messages": [{"role": "user", "content": "What is the current GDP of Bangladesh in 2026?"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "1", "body": {"messages": [{"role": "user", "content": "hello"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "1", "body": {"messages": [{"role": "user", "content": "Write a poem about rain"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "1", "body": {"messages": [{"role": "assistant", "content": "What is the current price?"}]}},
        {"op": "should_run_tool_loop", "auto_tools_env": "off", "body": {"messages": [{"role": "user", "content": "Latest Dhaka weather"}]}},
        # extract_tool_calls
        {"op": "extract_tool_calls", "response_body": {}},
        {"op": "extract_tool_calls", "response_body": {"choices": [{"message": {"content": "done"}}]}},
        {"op": "extract_tool_calls", "response_body": {"choices": [{"message": {"tool_calls": [tc_search, tc_url]}}]}},
        {"op": "extract_tool_calls", "response_body": {"choices": [{"message": {"tool_calls": [tc_search, tc_malformed]}}]}},  # UB-169b
        {"op": "extract_tool_calls", "response_body": {"choices": [{"message": {"tool_calls": [{"id": "c1", "type": "custom", "function": {"name": "web_search", "arguments": "{}"}}]}}]}},
        # truncate_json
        {"op": "truncate_json", "result": {"short": "ok", "long": "a" * 1050, "items": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], "num": 42}},
        {"op": "truncate_json", "result": {"exact": "b" * 1000, "eight": [1, 2, 3, 4, 5, 6, 7, 8]}},
        # gate_tool_call
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": '{"query":"hello"}'},
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": '{"query":"hello","max_results":5}'},
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": '{"query":"hello","max_results":6}'},
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": '{"query":"hello","extra":1}'},
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": "   "},
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": "[1, 2, 3]"},
        {"op": "gate_tool_call", "name": "web_search", "arguments_json": "{not json"},
        {"op": "gate_tool_call", "name": "open_url", "arguments_json": '{"url":"https://example.com"}'},
        {"op": "gate_tool_call", "name": "open_url", "arguments_json": '{"url":123}'},
        {"op": "gate_tool_call", "name": "rm_rf", "arguments_json": "{}"},
        # completion_to_sse_chunks
        {"op": "completion_to_sse_chunks", "final_body": {"created": 0, "choices": [{"message": {"content": "hi"}}]}},  # UB-169a
        {"op": "completion_to_sse_chunks", "final_body": {"id": "cmpl-9", "created": 1700000000, "model": "gemini-flash", "choices": [{"message": {"content": "Answer", "tool_calls": [tc_search]}, "finish_reason": "tool_calls"}]}},
        {"op": "completion_to_sse_chunks", "final_body": {"id": "", "model": "", "choices": [{"message": {"content": ""}, "finish_reason": "length"}]}},
        # simulate_tool_loop
        {
            "op": "simulate_tool_loop",
            "body": {"messages": "not-a-list"},
            "upstream_responses": [{"choices": [{"message": {"content": "ok"}}]}],
            "tool_outcomes": [],
        },
        {
            "op": "simulate_tool_loop",
            "body": {"messages": [{"role": "user", "content": "q"}]},
            "upstream_responses": [
                {"choices": [{"message": {"content": None, "tool_calls": [tc_search]}}]},
                {"choices": [{"message": {"content": "final answer"}}]},
            ],
            "tool_outcomes": ["completed"],
        },
        {
            "op": "simulate_tool_loop",
            "body": {"messages": [{"role": "user", "content": "q"}]},
            "upstream_responses": [
                {"choices": [{"message": {"content": None, "tool_calls": [tc_bad_name, tc_bad_args, tc_url]}}]},
                {"choices": [{"message": {"content": "handled"}}]},
            ],
            "tool_outcomes": ["failed"],
        },
        {
            "op": "simulate_tool_loop",
            "body": {"messages": [{"role": "user", "content": "q"}]},
            "max_iterations": 3,
            "upstream_responses": [
                {"choices": [{"message": {"tool_calls": [tc_search, tc_url]}}]},
                {"choices": [{"message": {"tool_calls": [tc_search, tc_url, tc_search]}}]},  # exceeds remaining 2 -> queued!
            ],
            "tool_outcomes": ["completed", "completed"],
        },
        {
            "op": "simulate_tool_loop",
            "body": {"messages": [{"role": "user", "content": "q"}]},
            "max_iterations": 1,  # UB-169c: executes tools even on final iteration!
            "upstream_responses": [
                {"choices": [{"message": {"tool_calls": [tc_search]}}]},
            ],
            "tool_outcomes": ["completed"],
        },
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

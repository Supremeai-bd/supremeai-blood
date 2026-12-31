"""Deterministic corpus generator for `response_guard` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "response_guard.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. purge_identity_bleed
    purge_cases = [
        None,
        "",
        "Hello world",
        "I am Gemini and I am a ChatGPT assistant.",
        "I am an Anthropic Claude model, I am GPT-4, I am gpt4, I am Llama, I am Mistral.",
        "Developed by Google, created by Meta, built by OpenAI, made by Anthropic, made by Mistral.",
        "Hugging Face and HuggingFace host models, metadata is not Meta!",
        "gemini-2.5 vs Claude3 vs OpenAI's API vs ChatGPT!",
        "সুপার মাই আই এবং সুপারমাইআই এবং সুপার এআই ও সুপার মি আই ভালো।",
        "সুপার   মাই\tআই কাজ করে।",
        "I AM A CLAUDE MODEL DEVELOPED BY ANTHROPIC.",
    ]
    for s in purge_cases:
        ops.append({"op": "purge_identity_bleed", "text": s})

    # 2. is_stub_content (including UB-083 marker false positives & Bengali codepoint counts)
    stub_cases = [
        None, "", "   ", "\t\n",
        "ok", "OK", "  Hello ", "hi", "test", "...", "n/a", "N/A", "none", "None",
        "a", "ab", "abc", "abcd", "  abc  ", "  abcd  ",
        "হ্য", "হ্যা", "হ্যাল", "কখগ", "কখগঘ",
        "Web Session Active",
        "Status: web session active now",
        "Authenticated via cookie",
        "Here is a 200-word deployment guide showing curl returns health=200 when ready.",
        "Check health=ok in your monitoring dashboard.",
        "A normal, helpful explanation of Python asyncio event loops.",
    ]
    for s in stub_cases:
        ops.append({"op": "is_stub_content", "text": s})

    # 3. is_degenerate_repetition (Signal 1 run, Signal 2 top-share, Signal 3 phrase loop, tail_chars, UB-084)
    degen_cases: list[tuple[str | None, int | None]] = [
        (None, None),
        ("", None),
        ("too short loop loop loop", None),
        ("normal sentence explaining how caching works in distributed gateway services cleanly.", None),
        # Signal 1: 9 vs 10 consecutive tokens
        (" ".join(["word"] * 9) + " end of a long enough normal trailing text here.", None),
        (" ".join(["word"] * 10) + " end of a long enough normal trailing text here.", None),
        # Bengali loop
        ("গরু " * 12, None),
        ("গরু " * 8 + "এটি একটি স্বাভাবিক বাক্য যা যথেষ্ট দীর্ঘ।", None),
        # UB-084: underscores ARE \w
        ("_ " * 25, None),
        # Case sensitivity: Hello/hello alternating is NOT a run nor >=60% single token
        ("Hello hello " * 25, None),
        # Signal 2: top-token share >= 0.6 over >= 40 tokens (without a 10-run)
        (" ".join(["alpha", "alpha", "alpha", "beta", "gamma"] * 10), None),  # 30/50 = 0.60 -> True
        (" ".join(["alpha", "alpha", "beta", "gamma", "delta"] * 10), None),  # 20/50 = 0.40 -> False
        # Signal 2 boundary: < 40 tokens fails Signal 2 even with high share (as long as run < 10)
        (" ".join(["alpha", "alpha", "alpha", "beta"] * 9), None),  # 36 tokens < 40 -> False
        # Signal 3: cyclic 3-word phrase loop >= 0.7 cover
        (" ".join(["one", "two", "three"] * 16), None),  # 48 tokens, 3-shingle repeats 16 times -> 48/48 = 1.0 -> True
        (" ".join(["a", "b", "c", "d", "e", "f", "g", "h"] * 8), None),  # 8-word loop -> True
        (" ".join([f"tok{i}" for i in range(60)]), None),  # all distinct -> False
        # tail_chars slicing: loop at start, clean tail vs clean start, loop at tail
        (("bad " * 12) + " ".join([f"clean{i}" for i in range(40)]), 100),
        ((" ".join([f"clean{i}" for i in range(40)])) + " " + ("bad " * 12), 100),
        ("bad " * 12, 0),
        ("bad " * 12, -5),
        # Punctuation-only long string -> 0 tokens -> False
        ("--- === *** --- === *** --- === *** --- === *** ---", None),
    ]
    for txt, tc in degen_cases:
        ops.append({"op": "is_degenerate_repetition", "text": txt, "tail_chars": tc})

    # 4. repair_markdown
    md_cases = [
        None, "", "   ",
        "plain text",
        "```python\nprint(1)\n```",
        "```python\nprint(1)\n   ",
        "```a```\n```b",
        "line1\n\n\n\nline2\n\n\nline3\n\n",
        "  ```js\nlet x = 1;\n\n\n\n  ",
        "```\n",
    ]
    for s in md_cases:
        ops.append({"op": "repair_markdown", "text": s})

    # 5. sanitize_response (dict forms, tool_calls, UB-085, string/scalar forms)
    san_vals: list[object] = [
        None,
        "",
        "ok",
        "abc",
        "A completely valid assistant reply.",
        123,
        1234,
        True,
        False,
        {"choices": [{"message": {"role": "assistant", "content": "Valid response text."}}]},
        {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        {"choices": [{"text": "Legacy completion text."}]},
        {"choices": [{"text": "hi"}]},
        {"content": "Top-level content answer."},
        {"reply": "Top-level reply answer."},
        {"content": "ok"},
        {"reply": "hi"},
        # Fallback overwrite from top-level content/reply into empty choices[0].message.content
        {"choices": [{"message": {"role": "assistant", "content": ""}}], "content": "Filled from top content"},
        {"choices": [{"message": {"role": "assistant", "content": ""}}], "reply": "Filled from top reply"},
        {"choices": [{"text": ""}], "content": "Filled text from top content"},
        # Valid & invalid OpenAI tool_calls envelopes
        {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\":\"Dhaka\"}"}}
        ]}}]},
        {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "a", "arguments": "{}"}},
            {"id": "call_2", "type": "function", "function": {"name": "b", "arguments": "[]"}},
        ]}}]},
        {"choices": [{"message": {"content": None, "tool_calls": []}}]},
        {"choices": [{"message": {"content": None, "tool_calls": "not-a-list"}}]},
        {"choices": [{"message": {"content": None, "tool_calls": [{"id": "  ", "type": "function", "function": {"name": "a", "arguments": "{}"}}]}}]},
        {"choices": [{"message": {"content": None, "tool_calls": [{"id": "c1", "type": "other", "function": {"name": "a", "arguments": "{}"}}]}}]},
        {"choices": [{"message": {"content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "", "arguments": "{}"}}]}}]},
        {"choices": [{"message": {"content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "a", "arguments": 123}}]}}]},
        # UB-085 trap: top-level "content":"ok" bypasses tool_calls check and fails as stub!
        {"content": "ok", "choices": [{"message": {"content": "", "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": "{}"}}
        ]}}]},
        # UB-083 inside dict: legitimate text mentioning health=200 rejected
        {"choices": [{"message": {"content": "Diagnostics show upstream health=200 across all 5 regions."}}]},
        {},
        {"choices": []},
    ]
    for v in san_vals:
        ops.append({"op": "sanitize_response", "value_json": json.dumps(v, separators=(",", ":"), ensure_ascii=False)})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

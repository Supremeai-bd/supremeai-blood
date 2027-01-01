#!/usr/bin/env python3
"""Deterministic corpus generator for M36 `web_grounding` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "web_grounding.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. classify_query (greetings, greeting+question, creative, fresh, factual, Bangla/Banglish, UB-153)
    for text in [
        "",
        "   ",
        "hello",
        "how are you?",
        "hey, what's up?",
        "how r u",
        "ki khobor?",
        "ধন্যবাদ",
        "hey what is the latest news in Dhaka today",
        "Write me a story about dragons",
        "একটা কবিতা লিখো",
        "history of Bangladesh",  # must NOT be blocked by \bstory\b
        "What is the weather in Comilla?",
        "today's stock price of NVDA",
        "আজকের খবর কী",
        "ajker dam koto",
        "Explain quantum entanglement",
        "Python vs Rust",
        "Python ki?",
        "kind king",  # word-boundary guard on 'ki'
        "পাইথন মানে কী",
        "বাংলাদেশের ইতিহাস",
        "Refactor this function cleanly",
        # UB-153(a) substring false positives
        "Rename the variable with an underscore",
        "somehow it works fine",
        # UB-153(b) creative preempts fresh
        "Write a short poem about today's weather",
    ]:
        rows.append({"op": "classify_query", "text": text})

    # 2. route_sources (fresh, factual, none)
    for text in [
        "breaking news today",
        "define recursion",
        "hello!",
    ]:
        rows.append({"op": "route_sources", "text": text})

    # 3. rank_results (stable trusted-first partition across href & url keys)
    rows.append(
        {
            "op": "rank_results",
            "results": [
                {"title": "Blog1", "href": "https://randomblog.example/a"},
                {"title": "Wiki", "href": "https://en.wikipedia.org/wiki/Blood"},
                {"title": "Blog2", "url": "https://other.example/b"},
                {"title": "Docs", "url": "https://docs.python.org/3/"},
                {"title": "Reuters", "href": "https://www.reuters.com/world/"},
                {"title": "NoUrl"},
            ],
        }
    )

    # 4. detect_web_need & last_user_query (incl. UB-153c empty latest user turn asymmetry)
    for msgs in [
        [],
        [{"role": "assistant", "content": "latest news"}],
        [{"role": "user", "content": "   latest news in BD   "}],
        [{"role": "user", "content": "latest news"}, {"role": "user", "content": ""}],
        [{"role": "user", "content": "latest news"}, {"role": "user", "content": [{"type": "text", "text": "hi"}]}],
        [{"role": "user", "content": "A" * 450}],
    ]:
        rows.append({"op": "detect_web_need", "messages": msgs})
        rows.append({"op": "last_user_query", "messages": msgs})

    # 5. format_web_results (truncation, newline folding, >5 cap, href/url & body/snippet fallbacks)
    rows.append(
        {
            "op": "format_web_results",
            "results": [
                {"title": "Line1\nLine2", "href": "  https://a.example  ", "body": "Body\nwith\nnewlines"},
                {"title": "T" * 140, "url": "https://b.example", "snippet": "S" * 250},
                {"title": "3", "href": "https://3.example", "body": "three"},
                {"title": "4", "href": "https://4.example", "body": "four"},
                {"title": "5", "href": "https://5.example", "body": "five"},
                {"title": "6-dropped", "href": "https://6.example", "body": "six"},
            ],
        }
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

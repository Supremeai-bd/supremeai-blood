"""Deterministic corpus generator for `trivial_input` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "trivial_input.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. normalise + classify across every closed-set phrase, punctuation, Bengali, boundary lengths
    phrases = [
        "", "   ", "!!!", "...",
        "hi", "Hi!", "HI!!!", "hii", "hey", "hello", "helo", "yo", "hola",
        "good morning", "Good   Afternoon!", "good evening...",
        "হাই", "হ্যালো", "হ্যালো।", "হ্যালো!", "হেলো", "শুভ সকাল", "শুভ সন্ধ্যা",
        "কেমন আছেন", "কেমন আছেন?", "কেমন আছো!", "How are you?",
        "সালাম", "আসসালামু আলাইকুম", "আসসালামু আলাইকুম!", "salam", "assalamu alaikum", "assalamualaikum",
        "thanks", "thank you!", "thx", "ty", "ok", "okay", "got it", "cool", "nice",
        "ধন্যবাদ", "ধন্যবাদ।", "থ্যাংকস", "ঠিক আছে", "আচ্ছা", "বুঝেছি",
        # Negatives & edge cases
        "hi_", "hi there", "hello there my good friend", "hi, what is our deploy status?",
        "good night", "bye", "thanks a lot for your help today",
        " " * 38 + "hi",  # 40 chars -> matches!
        " " * 39 + "hi",  # 41 chars -> > MAX_CHARS -> None!
        "   আসসালামু আলাইকুম   ",  # 22 scalars (>40 UTF-8 bytes!) -> matches!
        "আ" * 40,
        "আ" * 41,
        "Hi\t\n\r!", "hi\u00a0", "HOLA!!", "OKAY???",
    ]
    for p in phrases:
        ops.append({"op": "normalise", "text": p})
        ops.append({"op": "classify", "prompt": p})

    # 2. trivial_reply full body matrix (locale precedence, UB-082 quirks, negatives, malformed JSON)
    bodies: list[object] = [
        {"messages": [{"role": "user", "content": "hi"}]},
        {"messages": [{"role": "user", "content": "Hi!"}]},
        {"messages": [{"role": "user", "content": "হ্যালো"}]},
        {"messages": [{"role": "user", "content": "কেমন আছেন?"}]},
        {"messages": [{"role": "user", "content": "আসসালামু আলাইকুম"}]},
        {"messages": [{"role": "user", "content": "salam"}]},
        {"messages": [{"role": "user", "content": "ধন্যবাদ"}]},
        {"messages": [{"role": "user", "content": "thank you"}]},
        # Locale overrides
        {"messages": [{"role": "user", "content": "hi"}], "language_pref": "bn"},
        {"messages": [{"role": "user", "content": "hi"}], "language_pref": "BN-BD"},
        {"messages": [{"role": "user", "content": "হ্যালো"}], "language_pref": "en-US"},
        {"messages": [{"role": "user", "content": "hi"}], "language": "bn"},
        {"messages": [{"role": "user", "content": "হাই"}], "language": "en"},
        {"messages": [{"role": "user", "content": "hi"}], "language_pref": "", "language": "bn"},
        {"messages": [{"role": "user", "content": "hi"}], "language_pref": "fr", "language": "bn"},
        {"messages": [{"role": "user", "content": "হাই"}], "language_pref": "fr"},
        {"messages": [{"role": "user", "content": "hi"}], "language_pref": 123},
        # Model handling (UB-082(b,c))
        {"messages": [{"role": "user", "content": "hi"}], "model": "claude-opus-4.6"},
        {"messages": [{"role": "user", "content": "hi"}], "model": ""},
        {"messages": [{"role": "user", "content": "hi"}], "model": None},
        {"messages": [{"role": "user", "content": "hi"}], "model": 0},
        {"messages": [{"role": "user", "content": "hi"}], "model": False},
        {"messages": [{"role": "user", "content": "hi"}], "model": 42},
        # UB-082(a): source_search presence vs tool truthiness
        {"messages": [{"role": "user", "content": "hi"}], "source_search": True},
        {"messages": [{"role": "user", "content": "hi"}], "source_search": False},
        {"messages": [{"role": "user", "content": "hi"}], "source_search": None},
        {"messages": [{"role": "user", "content": "hi"}], "tools": []},
        {"messages": [{"role": "user", "content": "hi"}], "tools": [{"type": "function"}]},
        {"messages": [{"role": "user", "content": "hi"}], "tool_choice": "auto"},
        {"messages": [{"role": "user", "content": "hi"}], "tool_choice": ""},
        {"messages": [{"role": "user", "content": "hi"}], "functions": [{"name": "f"}]},
        {"messages": [{"role": "user", "content": "hi"}], "function_call": "auto"},
        # Structural negatives
        {"messages": []},
        {"messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]},
        {"messages": [{"role": "assistant", "content": "hi"}]},
        {"messages": [{"role": "user", "content": [{"type": "text", "text": "hi"}]}]},
        {"messages": [{"role": "user", "content": 123}]},
        {"messages": [{"role": "user", "content": None}]},
        {"messages": [None]},
        {"messages": "hi"},
        {},
        {"messages": [{"role": "user", "content": "hi, deploy status?"}]},
        {"messages": [{"role": "user", "content": "x" * 200}]},
    ]
    for b in bodies:
        ops.append({"op": "trivial_reply", "body_json": json.dumps(b, separators=(",", ":"), ensure_ascii=False)})
    # Non-object JSON and invalid JSON
    for raw in ["[]", "123", "\"hi\"", "null", "{bad"]:
        ops.append({"op": "trivial_reply", "body_json": raw})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

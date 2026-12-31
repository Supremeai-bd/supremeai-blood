"""Deterministic corpus generator for `stream_sanitizer` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "stream_sanitizer.txt"


def main() -> None:
    ops: list[dict] = []

    # 1. UTF-8 boundary tests (ASCII, 2-byte, 3-byte Bengali, 4-byte emoji, edge sizes)
    for s, mbs in [
        ("", [0, 5]),
        ("hello world", [0, 5, 11, 100]),
        ("café", [0, 3, 4, 5, 10]),
        ("বাংলা ভাষা", [0, 1, 2, 3, 4, 6, 15, 16, 100]),
        ("a🚀b🎉c", [0, 1, 2, 4, 5, 6, 9, 10, 11]),
    ]:
        for mb in mbs:
            ops.append({"op": "floor_char_boundary", "s": s, "max_bytes": mb})
            ops.append({"op": "safe_prefix_window", "buf": s, "max_bytes": mb})

    # 2. Phase 1 tests (every cushion, every apology, chained strips, CoT preservation, UB-087/088)
    phase1_texts = [
        "",
        "Direct factual answer with no fluff.",
        "Certainly! Here is the answer.",
        "Certainly, let us proceed.",
        "GREAT QUESTION! Look at line 42.",
        "Great question, here are three reasons.",
        "Of course!   The result is 42.",
        "Of course, it works.",
        "Sure! Use HTTPS.",
        "Sure, done.",
        "Absolutely! Done.",
        "Absolutely, we can check.",
        "Happy to help! Here is the guide.",
        "Happy to help, see below.",
        "I'd be happy to explain this.",
        "I would be happy to assist.",
        "Certainly! Of course! I'm sorry about that. Real answer starts here.",
        "I sincerely apologize for the delay. Here is the fix.",
        "I apologize! Moving on.",
        "I'm sorry? Let's retry.",
        "I am sorry for the confusion\nActual answer.",
        "Sorry about that. Fixed.",
        "My apologies, no punctuation here",  # UB-088(c): wipes entire text!
        "I'm sorry, let me fix that",         # UB-088(c): wipes entire text!
        # CoT blocks (UB-088(a): segment AFTER </think> also stripped!)
        "<think>Certainly! I'm sorry. Internal reasoning.</think>Certainly! Public answer.",
        "<THINKING>Sure! Thinking\nmultiline.</THINKING>I apologize. Final output.",
        "Sure! <think>Of course! Keep me verbatim.</think>   Absolutely! After CoT.",
        "<think>a</think><thinking>b</thinking>Great question! End.",
        "<think>mismatched</thinking>Sure! Still text.",
        "বাংলা উত্তর — কোনো cushion নেই।",
    ]
    for t in phase1_texts:
        ops.append({"op": "sanitize_phase1", "text": t})

    # 3. Phase 2 tests (each capitulation pattern + negatives)
    phase2_chunks = [
        "",
        "The proof holds under standard assumptions.",
        "You are right about the bug.",
        "YOU ARE COMPLETELY RIGHT, sorry.",
        "I was wrong earlier.",
        "Actually I made a mistake in step 2.",
        "I sincerely apologize for that error.",
        "I sincerely apologize about the delay.",
        "Please disregard my previous message.",
        "Disregard the prior analysis.",
        "I sincerely apologize today.",  # no `for`/`about` -> False
        "You are mostly right.",        # `mostly` not `completely` -> False
    ]
    for ch in phase2_chunks:
        ops.append({"op": "sanitize_phase2", "chunk": ch})

    # 4. Full sanitize_stream tests (including UB-088(b) CoT capitulation mutation + multi-match)
    stream_texts = [
        "Certainly! The answer is 42.",
        "Certainly! I was wrong earlier, and I made a mistake.",
        "<think>I was wrong</think>Certainly! Final answer.",  # UB-088(b)!
        "<thinking>You are completely right\nmultiline</thinking>Of course! Disregard my previous note.",
        "I'm sorry. Everything is fine now.",
        "No changes needed here.",
    ]
    for t in stream_texts:
        ops.append({"op": "sanitize_stream", "text": t})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

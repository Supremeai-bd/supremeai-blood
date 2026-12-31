"""Deterministic corpus generator for `route_arbiter` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "route_arbiter.txt"


def main() -> None:
    ops: list[dict] = []

    rich_slots = [
        {"provider": "groq", "name": "groq-1", "rank_latency_ms": 900.0, "remaining_free": 40, "free_limit": 100, "consecutive_failures": 0, "vision_ok": False},
        {"provider": "groq", "name": "groq-2", "rank_latency_ms": 200.0, "remaining_free": 80, "free_limit": 100, "consecutive_failures": 1, "vision_ok": False},
        {"provider": "kilo", "name": "kilo-1", "rank_latency_ms": 300.0, "remaining_free": None, "free_limit": None, "consecutive_failures": 0, "vision_ok": False},
        {"provider": "gemini", "name": "gem-1", "rank_latency_ms": 250.0, "remaining_free": 90, "free_limit": 100, "consecutive_failures": 0, "vision_ok": True},
        {"provider": "openrouter", "name": "or-1", "rank_latency_ms": 400.0, "remaining_free": 80, "free_limit": 100, "consecutive_failures": 0, "vision_ok": True},
        {"provider": "openrouter", "name": "or-text-only", "rank_latency_ms": 100.0, "remaining_free": 100, "free_limit": 100, "consecutive_failures": 0, "vision_ok": False},
        {"provider": "sambanova", "name": "sn-1", "rank_latency_ms": 350.0, "remaining_free": 70, "free_limit": 100, "consecutive_failures": 0, "vision_ok": False},
        {"provider": "mistral", "name": "mis-1", "rank_latency_ms": 500.0, "remaining_free": 60, "free_limit": 100, "consecutive_failures": 2, "vision_ok": False},
        {"provider": "openai", "name": "oai-1", "rank_latency_ms": 600.0, "remaining_free": 50, "free_limit": 100, "consecutive_failures": 0, "vision_ok": True},
    ]

    # Tied-score slots to verify stable sort order against Timsort!
    tied_slots = [
        {"provider": "groq", "name": "slot-a", "rank_latency_ms": 0.0, "vision_ok": False},
        {"provider": "gemini", "name": "slot-b", "rank_latency_ms": 0.0, "vision_ok": True},
        {"provider": "openrouter", "name": "slot-c", "rank_latency_ms": 0.0, "vision_ok": True},
        {"provider": "kilo", "name": "slot-d", "rank_latency_ms": 0.0, "vision_ok": False},
        {"provider": "groq", "name": "slot-a", "rank_latency_ms": 50.0, "vision_ok": False},  # duplicate name deduped!
    ]

    # 1. Relay-only models
    for m in ["supremeai-web", "supremeai/web", "supremeai-webhook", "supremeai/stealth", "SUPREMEAI/GHOST_GEMINI"]:
        ops.append({"op": "choose_best_route", "has_squad": True, "slots": rich_slots, "requested_model": m, "preferred_provider": "groq", "stealth_available": False, "has_image": False})

    # 2. API-only models (UB-112(c): insertion order preserved, no route_score sort, stealth forbidden)
    for pref in [None, "auto", "stealth", "openrouter", "groq"]:
        for img in [False, True]:
            ops.append({"op": "choose_best_route", "has_squad": True, "slots": rich_slots, "requested_model": "supremeai-api", "preferred_provider": pref, "stealth_available": True, "has_image": img})
    ops.append({"op": "choose_best_route", "has_squad": False, "slots": [], "requested_model": "supremeai/api", "preferred_provider": None, "stealth_available": True, "has_image": False})

    # 3. Every model cascade + latency target + UB-112(b) alias fallthroughs
    models = [
        "", "auto", "supreme-spark", "supremeai-spark", "supremeai-fast",
        "supreme-core", "supreme-reason", "supremeai-reasoning",
        "supreme-deep", "supremeai-deep-research", "custom-model",
    ]
    for m in models:
        ops.append({"op": "choose_best_route", "has_squad": True, "slots": rich_slots, "requested_model": m, "preferred_provider": None, "stealth_available": True, "has_image": False})
        ops.append({"op": "choose_best_route", "has_squad": True, "slots": rich_slots, "requested_model": m, "preferred_provider": "mistral", "stealth_available": True, "has_image": False})
        ops.append({"op": "choose_best_route", "has_squad": True, "slots": rich_slots, "requested_model": m, "preferred_provider": "groq", "stealth_available": True, "has_image": True})

    # 4. Tied scores + cascade order stability (proves exact cascade order on ties!)
    for m in ["supreme-spark", "supreme-reason", "supreme-deep", "supremeai-fast"]:
        ops.append({"op": "choose_best_route", "has_squad": True, "slots": tied_slots, "requested_model": m, "preferred_provider": None, "stealth_available": False, "has_image": False})

    # 5. Empty squad / no squad -> stealth fallback (text vs image)
    for has_sq in [False, True]:
        for stealth in [False, True]:
            for img in [False, True]:
                ops.append({"op": "choose_best_route", "has_squad": has_sq, "slots": [], "requested_model": "supreme-core", "preferred_provider": None, "stealth_available": stealth, "has_image": img})

    # 6. Preferred provider = "auto" / "stealth" / non-existent
    for pref in ["auto", "stealth", "nonexistent", "openai"]:
        ops.append({"op": "choose_best_route", "has_squad": True, "slots": rich_slots, "requested_model": "supreme-core", "preferred_provider": pref, "stealth_available": True, "has_image": False})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

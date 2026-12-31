#!/usr/bin/env python3
"""Deterministic corpus generator for M24 `request_trace` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "request_trace.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. Empty trace (no stages, no metadata)
    rows.append({"op": "new", "now": 100.0, "model": ""})
    rows.append({"op": "total_ms", "now": 100.0})
    rows.append({"op": "server_timing", "now": 100.0025})
    rows.append({"op": "log", "now": 100.0025})
    # Second log is sealed -> None
    rows.append({"op": "log", "now": 100.050})

    # 2. Full canonical 5-stage chat path with accumulation + ties-to-even formatting
    rows.append({"op": "new", "now": 50.0, "model": "supreme-spark"})
    rows.append({"op": "mark", "stage": "auth", "now": 50.0015})
    rows.append({"op": "mark", "stage": "persist", "now": 50.0040})
    rows.append({"op": "mark", "stage": "context", "now": 50.01525})
    rows.append({"op": "mark", "stage": "route", "now": 50.0160})
    rows.append({"op": "mark", "stage": "upstream", "now": 50.250})
    rows.append({"op": "mark", "stage": "upstream", "now": 50.3755})
    rows.append({"op": "mark", "stage": "persist", "now": 50.3780})
    rows.append({"op": "set_meta", "lane": "stealth-webhook", "provider": "ghost_gemini"})
    rows.append({"op": "total_ms", "now": 50.380})
    rows.append({"op": "server_timing", "now": 50.380})
    rows.append({"op": "log", "now": 50.380})
    # Sealed double-emit guard
    rows.append({"op": "log", "now": 50.500})

    # 3. UB-117(a): mark_finished seals log ONLY, NOT mark()!
    rows.append({"op": "new", "now": 10.0, "model": "gpt-4o"})
    rows.append({"op": "mark", "stage": "auth", "now": 10.002})
    rows.append({"op": "mark_finished"})
    rows.append({"op": "mark", "stage": "route", "now": 10.007})
    rows.append({"op": "server_timing", "now": 10.010})
    rows.append({"op": "log", "now": 10.010})

    # 4. UB-117(b) & (c): Stage name sanitization (ASCII punctuation, empty, Unicode Greek/Latin/Bengali, log injection)
    rows.append({"op": "new", "now": 200.0, "model": "supreme-auto"})
    for idx, st in enumerate([
        "a b;c,d",
        "!!!",
        "",
        "α_β-1",
        "বাংলা",
        "café-stage",
        "x=1 injected",
        "stage_8-ok",
        "stage_9_overflow_header_but_in_log",
        "stage_10_also_in_log",
    ]):
        rows.append({"op": "mark", "stage": st, "now": 200.0 + (idx + 1) * 0.00125})
    rows.append({"op": "set_meta", "lane": "api-squad", "provider": ""})
    # Server-Timing caps at 8 stages + total; log prints ALL 10 unsanitized!
    rows.append({"op": "server_timing", "now": 200.020})
    rows.append({"op": "log", "now": 200.020})

    # 5. Half-to-even rounding edges (.5, 1.5, 2.5, 3.5 ms)
    rows.append({"op": "new", "now": 0.0, "model": "tie-test"})
    rows.append({"op": "mark", "stage": "s05", "now": 0.0005})
    rows.append({"op": "mark", "stage": "s15", "now": 0.0020})
    rows.append({"op": "mark", "stage": "s25", "now": 0.0045})
    rows.append({"op": "mark", "stage": "s35", "now": 0.0080})
    rows.append({"op": "server_timing", "now": 0.0105})
    rows.append({"op": "log", "now": 0.0105})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

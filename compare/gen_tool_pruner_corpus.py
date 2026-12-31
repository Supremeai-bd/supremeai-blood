"""Deterministic corpus generator for `tool_pruner` parity (apps/gateway/tool_pruner.py)."""

from __future__ import annotations

import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "tool_pruner.txt"


def _emit(ops: list[dict], obj: dict) -> None:
    ops.append(obj)


def main() -> None:
    ops: list[dict] = []

    # 1. unigrams edge cases (ASCII, uppercase, underscores, digits, punctuation, non-ASCII / UB-074)
    for text in [
        "",
        "   ",
        "hello world",
        "Search_SQL Weather! 2026",
        "UPPER_CASE_123 foo-bar.baz/qux",
        "___ a1 b2 c3 ___",
        "বাংলা টুল খোঁজো",
        "বাংলা mixed_token 42 প্রশ্ন",
        "café naïve über resume",
        "a" * 80,
        "one\ttwo\nthree\rfour",
        "!@#$%^&*()-+=[]{}|;:',.<>?/~`",
    ]:
        _emit(ops, {"op": "unigrams", "text": text})

    base_tools = [
        {"name": "weather_forecast", "description": "get weather forecast rain temperature wind", "tokens": 120},
        {"name": "sql_query", "description": "execute postgres sql database select table rows", "tokens": 250},
        {"name": "git_status", "description": "inspect git repository branch commit diff status", "tokens": 90},
        {"name": "web_search", "description": "search internet web pages news articles query", "tokens": 180},
        {"name": "email_send", "description": "send smtp email message inbox recipient subject", "tokens": 160},
        {"name": "calendar_book", "description": "schedule meeting calendar invite date time", "tokens": 200},
    ]

    # 2. cache_key determinism, permutation invariance, threshold clamping & 6-decimal rounding (UB-073)
    for thresh in [-2.0, -0.0, 0.0, 0.0000004, 0.0000006, 0.123456, 0.45, 0.4500001, 0.4500004, 0.5, 0.72, 0.9999994, 0.9999999, 1.0, 1.5, 99.0]:
        _emit(ops, {"op": "cache_key", "query": "check weather forecast", "tools": base_tools, "threshold": thresh})
    _emit(ops, {"op": "cache_key", "query": "check weather forecast", "tools": list(reversed(base_tools)), "threshold": 0.45})
    _emit(ops, {"op": "cache_key", "query": "", "tools": [], "threshold": 0.45})
    _emit(ops, {"op": "cache_key", "query": "বাংলা query", "tools": base_tools[:2], "threshold": 0.333333})

    # 3. Empty query & empty tools & zero/negative tokens
    _emit(ops, {"op": "clear_cache"})
    _emit(ops, {"op": "route_tools", "query": "", "tools": base_tools, "threshold": 0.45, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "!!! ---", "tools": base_tools, "threshold": 0.0, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "বাংলা টুল", "tools": base_tools, "threshold": 0.0, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "weather", "tools": [], "threshold": 0.45, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "weather", "tools": [{"name": "w", "description": "weather", "tokens": 0}], "threshold": 0.0, "use_cache": False})
    _emit(ops, {"op": "route_tools", "query": "weather", "tools": [{"name": "w", "description": "weather", "tokens": -50}, {"name": "s", "description": "sql", "tokens": 100}], "threshold": 0.2, "use_cache": False})

    # 4. UB-072: stale description poisoning on cache hit, clear_cache recovery, duplicate tool names fanout
    _emit(ops, {"op": "clear_cache"})
    t_initial = [
        {"name": "search", "description": "weather forecast rain temperature", "tokens": 100},
        {"name": "calc", "description": "math arithmetic sum multiply", "tokens": 100},
    ]
    t_mutated = [
        {"name": "search", "description": "postgres vacuum analyze index", "tokens": 400},
        {"name": "calc", "description": "math arithmetic sum multiply", "tokens": 100},
    ]
    _emit(ops, {"op": "route_tools", "query": "weather forecast rain", "tools": t_initial, "threshold": 0.3, "use_cache": True})
    # Cache hit returns stale retained name "search" despite completely different description & tokens!
    _emit(ops, {"op": "route_tools", "query": "weather forecast rain", "tools": t_mutated, "threshold": 0.3, "use_cache": True})
    # use_cache=False bypasses cache without mutating it
    _emit(ops, {"op": "route_tools", "query": "weather forecast rain", "tools": t_mutated, "threshold": 0.3, "use_cache": False})
    # Cache still poisoned until clear_cache
    _emit(ops, {"op": "route_tools", "query": "weather forecast rain", "tools": t_mutated, "threshold": 0.3, "use_cache": True})
    _emit(ops, {"op": "clear_cache"})
    _emit(ops, {"op": "route_tools", "query": "weather forecast rain", "tools": t_mutated, "threshold": 0.3, "use_cache": True})

    # Duplicate tool names: miss retains 1, hit retains BOTH
    _emit(ops, {"op": "clear_cache"})
    t_dups = [
        {"name": "dup", "description": "weather forecast rain", "tokens": 40},
        {"name": "dup", "description": "postgres sql vacuum", "tokens": 60},
        {"name": "other", "description": "email inbox", "tokens": 100},
    ]
    _emit(ops, {"op": "route_tools", "query": "weather forecast", "tools": t_dups, "threshold": 0.3, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "weather forecast", "tools": t_dups, "threshold": 0.3, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "weather forecast", "tools": t_dups, "threshold": 0.3, "use_cache": False})

    # 5. UB-073: 6-decimal cache collision
    _emit(ops, {"op": "clear_cache"})
    _emit(ops, {"op": "route_tools", "query": "sql database query", "tools": base_tools, "threshold": 0.4500001, "use_cache": True})
    _emit(ops, {"op": "route_tools", "query": "sql database query", "tools": base_tools, "threshold": 0.4500004, "use_cache": True})

    # 6. UB-074: threshold=1.0 exact-match IEEE-754 Neumaier boundary (1..12 words) & batch non-monotonicity
    _emit(ops, {"op": "clear_cache"})
    for k in range(1, 13):
        words = " ".join(f"w{i}" for i in range(k))
        # Tool name is w0, description is remaining words so name + " " + description == words
        t_name = "w0"
        t_desc = " ".join(f"w{i}" for i in range(1, k))
        _emit(ops, {
            "op": "route_tools",
            "query": words,
            "tools": [{"name": t_name, "description": t_desc, "tokens": 10 * k}],
            "threshold": 1.0,
            "use_cache": False,
        })

    # Batch IDF distractor swing: alone rejected, with 40 distractors retained!
    target_tool = {"name": "alpha", "description": "beta delta", "tokens": 100}
    _emit(ops, {"op": "route_tools", "query": "alpha beta gamma", "tools": [target_tool], "threshold": 0.65, "use_cache": False})
    distractors = [{"name": f"d{i}", "description": "delta noise", "tokens": 50} for i in range(40)]
    _emit(ops, {"op": "route_tools", "query": "alpha beta gamma", "tools": [target_tool] + distractors, "threshold": 0.65, "use_cache": False})

    # 7. Threshold sweeps over realistic tool queries
    queries = [
        "weather rain temperature",
        "postgres sql select table",
        "git branch commit diff",
        "search web news articles",
        "send email inbox recipient",
        "schedule calendar meeting date",
        "weather and sql query",
        "completely unrelated banana zebra",
        "sql_query",
        "git_status weather_forecast",
    ]
    for q in queries:
        for th in [-0.1, 0.0, 0.1, 0.25, 0.45, 0.6, 0.85, 1.0, 1.2]:
            _emit(ops, {"op": "route_tools", "query": q, "tools": base_tools, "threshold": th, "use_cache": True})

    # 8. Seeded randomized stateful workload (250 ops with cache hits, misses, clears, varied toolsets)
    rng = random.Random(20261231)
    vocab = [
        "alpha", "beta", "gamma", "delta", "sql", "http", "cache", "auth",
        "token", "model", "route", "stream", "parse", "index", "query",
        "score", "graph", "queue", "retry", "metric", "audit", "guard",
    ]
    for step in range(250):
        if step % 37 == 0:
            _emit(ops, {"op": "clear_cache"})
            continue
        n_tools = rng.randint(0, 8)
        tools = []
        for idx in range(n_tools):
            t_name = f"tool_{rng.randint(0, 5)}"
            desc_words = [rng.choice(vocab) for _ in range(rng.randint(0, 7))]
            tools.append({
                "name": t_name,
                "description": " ".join(desc_words),
                "tokens": rng.choice([0, 25, 50, 100, 150, 200, 320]),
            })
        q_words = [rng.choice(vocab) for _ in range(rng.randint(0, 5))]
        if rng.random() < 0.08:
            q_words.append("বাংলা")
        q = " ".join(q_words)
        th = rng.choice([-0.5, 0.0, 0.05, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0, 1.5])
        use_cache = rng.random() < 0.75
        if rng.random() < 0.1:
            _emit(ops, {"op": "cache_key", "query": q, "tools": tools, "threshold": th})
        else:
            _emit(ops, {
                "op": "route_tools",
                "query": q,
                "tools": tools,
                "threshold": th,
                "use_cache": use_cache,
            })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

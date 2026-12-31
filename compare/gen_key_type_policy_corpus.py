#!/usr/bin/env python3
"""Deterministic corpus generator for M29 `key_type_policy` parity."""
from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "key_type_policy.txt"


def main() -> None:
    rows: list[dict] = []

    # 1. Fail-closed catalog validation errors
    bad_catalogs = [
        "{not-json",
        "[]",
        json.dumps({"schema_version": "wrong/1", "types": {"a": {}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": "not-obj"}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["m"], "zeta": 1, "alpha": 2}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"lane": "batch", "scopes": ["chat"], "models": ["m"]}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": [], "models": ["m"]}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["admin"], "models": ["m"]}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["   "]}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["m", "m"]}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"lane": "serving", "scopes": ["chat"], "models": []}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["m"], "rate_limit": {}}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["m"], "rate_limit": {"bad": 1}}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["m"], "rate_limit": {"max_requests": True}}}}),
        json.dumps({"schema_version": "gateway-key-types/1", "types": {"a": {"scopes": ["chat"], "models": ["m"], "rate_limit": {"window_seconds": 0}}}}),
    ]
    for raw in bad_catalogs:
        rows.append({"op": "load", "raw": raw})

    # While catalog is corrupt: enforce returns honest 503, allowed_models returns [], admin_summary returns error
    rows.append({"op": "enforce", "key_type": "unified", "model": "supreme-spark"})
    rows.append({"op": "enforce", "key_type": None, "model": "supreme-spark"})
    rows.append({"op": "allowed_models", "key_type": "unified"})
    rows.append({"op": "admin_summary"})

    # 2. Valid catalog including UB-122(a) strip-duplicate bypass + train lane + rate limits + Bangla descriptions
    valid_cat = {
        "schema_version": "gateway-key-types/1",
        "types": {
            "unified": {
                "description": "All serving models",
                "description_bn": "সব মডেল",
                "lane": "serving",
                "scopes": ["chat", "models"],
                # UB-122(a): duplicate check before strip lets both through!
                "models": ["supreme-spark", " supreme-spark ", "supreme-pro"],
                "rate_limit": {"max_requests": 120, "window_seconds": 60},
            },
            "task-coding": {
                "description": "Coding lane only",
                "lane": "serving",
                "scopes": ["chat"],
                "models": ["code-v1", "None"],
                "rate_limit": {"max_requests": 30},
            },
            "train": {
                "description": "Offline train key",
                "lane": "train",
                "scopes": ["models"],
                "models": [],
            },
        },
    }
    rows.append({"op": "load", "raw": json.dumps(valid_cat, ensure_ascii=False)})
    rows.append({"op": "admin_summary"})

    # 3. allowed_models_for
    for kt in [None, "", "   ", "unified", " task-coding ", "train", "nonexistent"]:
        rows.append({"op": "allowed_models", "key_type": kt})

    # 4. enforce_model_permission (allow, 403 out-of-type, 403 unknown type, 403 train-lane, UB-122b _tool_iteration bypass, UB-122c empty model)
    rows.append({"op": "enforce", "key_type": None, "model": "anything"})
    rows.append({"op": "enforce", "key_type": "   ", "model": "anything"})
    rows.append({"op": "enforce", "key_type": "unified", "model": "supreme-spark"})
    rows.append({"op": "enforce", "key_type": "unified", "model": "supreme-ultra"})
    rows.append({"op": "enforce", "key_type": "task-coding", "model": "code-v1"})
    rows.append({"op": "enforce", "key_type": "task-coding", "model": "supreme-pro"})
    rows.append({"op": "enforce", "key_type": "train", "model": "supreme-spark"})
    # UB-122(b) HIGH SECURITY BYPASS: client sends `_tool_iteration: true` on train-lane key!
    rows.append({"op": "enforce", "key_type": "train", "model": "supreme-spark", "tool_iteration": True})
    # UB-122(c): empty model passes through even for train-lane key!
    rows.append({"op": "enforce", "key_type": "train", "model": "   "})
    rows.append({"op": "enforce", "key_type": "ghost-type", "model": "supreme-spark"})
    rows.append({"op": "enforce", "key_type": "train", "body_is_dict": False, "model": "supreme-spark"})

    # 5. filter_models_list (incl. UB-122c None -> "None" coercion)
    mids = ["supreme-spark", "supreme-pro", "code-v1", None, "other"]
    for kt in [None, "unified", "task-coding", "train", "unknown"]:
        rows.append({"op": "filter_models", "key_type": kt, "models": mids})

    # 6. default_rate_limit
    for kt in [None, "", "unified", "task-coding", "train", "unknown"]:
        rows.append({"op": "default_rl", "key_type": kt})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

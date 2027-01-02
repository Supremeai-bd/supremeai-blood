#!/usr/bin/env python3
"""Generate deterministic parity corpus for M54 openapi_validator."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "openapi_validator.txt"

ops: list[dict] = []

# 1. operations extraction edge cases
ops.append({"op": "operations", "schema": {}})
ops.append({"op": "operations", "schema": {"paths": None}})
ops.append({"op": "operations", "schema": {"paths": {"/empty": None, "/nonobj": {"get": "not-a-dict", "post": None, "parameters": [{"name": "x"}]}}}})
ops.append({"op": "operations", "schema": {"paths": {
    "/all": {
        "get": {"operationId": "op_get"},
        "post": {"operationId": "op_post"},
        "put": {"operationId": "op_put"},
        "patch": {"operationId": "op_patch"},
        "delete": {"operationId": "op_delete"},
        "head": {"operationId": "op_head"},
        "options": {"operationId": "op_options"},
        "trace": {"operationId": "op_trace"},
        "connect": {"operationId": "ignored_connect"},
        "x-custom": {"operationId": "ignored_ext"},
    },
    "/case": {
        "get": {"operationId": "first_lower"},
        "GET": {"operationId": "second_upper"},
        "Post": {},
    },
}}})

# 2. compare parity cases (identical, missing, stale, renamed, null vs str opId, bool/int opId, 49 vs 50 threshold)
base = {"paths": {
    "/health": {"get": {"operationId": "health_get"}},
    "/v1/chat/completions": {"post": {"operationId": "chat_post"}},
    "/v1/models": {"get": {"operationId": "models_get"}},
}}
ops.append({"op": "compare", "live": base, "committed": base})
ops.append({
    "op": "compare",
    "live": {"paths": {
        "/health": {"get": {"operationId": "health_v2"}},
        "/v1/chat/completions": {"post": {"operationId": "chat_post"}},
        "/v1/new": {"put": {"operationId": "new_put"}, "patch": {}},
    }},
    "committed": base,
})
ops.append({
    "op": "compare",
    "live": {"paths": {"/a": {"get": {}}, "/b": {"post": {"operationId": None}}, "/c": {"get": {"operationId": True}}}},
    "committed": {"paths": {"/a": {"get": {"operationId": None}}, "/b": {"post": {"operationId": "b1"}}, "/c": {"get": {"operationId": 1}}}},
})

# 49 operations (< 50 guard) vs 50 operations (>= 50 guard)
s49 = {"paths": {f"/ep/{i:02d}": {"get": {"operationId": f"op_{i:02d}"}} for i in range(49)}}
s50 = {"paths": {f"/ep/{i:02d}": {"get": {"operationId": f"op_{i:02d}"}} for i in range(50)}}
ops.append({"op": "compare", "live": s49, "committed": s49})
ops.append({"op": "compare", "live": s50, "committed": s50})
ops.append({"op": "compare", "live": s50, "committed": s49})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

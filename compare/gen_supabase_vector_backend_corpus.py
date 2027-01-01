#!/usr/bin/env python3
"""Generate deterministic parity corpus for supabase_vector_backend."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus" / "supabase_vector_backend.txt"

ops: list[dict] = []

# 1. Sticky is_available cache (false sticks, attr_raises sticks false, true sticks)
ops.append({"op": "new"})
ops.append({"op": "is_available", "client_present": False, "attr_raises": False})
ops.append({"op": "is_available", "client_present": True, "attr_raises": False})
ops.append({"op": "new"})
ops.append({"op": "is_available", "client_present": True, "attr_raises": True})
ops.append({"op": "is_available", "client_present": True, "attr_raises": False})
ops.append({"op": "new"})
ops.append({"op": "is_available", "client_present": True, "attr_raises": False})
ops.append({"op": "is_available", "client_present": False, "attr_raises": True})

# 2. Upsert: unavailable, client_raises, int & str exp_id, success vs non-success importance,
#    exact 8000-char content & 1000-char response truncation including multibyte UTF-8 (Bangla + emoji)
ops.append({"op": "new"})
ops.append({"op": "upsert", "client_present": False, "exp_id": 1, "text": "x", "embedding": [0.1], "result": "success"})
ops.append({"op": "new"})
ops.append({"op": "upsert", "client_present": True, "client_raises": True, "exp_id": 1, "text": "x", "embedding": [0.1], "result": "success"})
ops.append({"op": "upsert", "client_present": True, "exp_id": 42, "text": "deploy api", "embedding": [0.1, 0.2, 0.3], "result": "success", "response_text": "ok", "user_id": "u-1"})
ops.append({"op": "upsert", "client_present": True, "exp_id": "42", "text": "deploy api", "embedding": [0.1, 0.2, 0.3], "result": "failure", "response_text": "boom", "user_id": "u-2"})
ops.append({"op": "upsert", "client_present": True, "exp_id": "exp-special/99", "text": "", "embedding": [], "result": "SUCCESS", "response_text": "", "user_id": ""})
ops.append({"op": "upsert", "client_present": True, "exp_id": 100, "text": "a" * 8050, "embedding": [0.5], "result": "success", "response_text": "r" * 1050, "user_id": "u-trunc"})
ops.append({"op": "upsert", "client_present": True, "exp_id": 101, "text": "বা" * 8005, "embedding": [0.25], "result": "partial", "response_text": "🚀" * 1005, "user_id": "u-utf8"})

# 3. Query: unavailable, rpc_raises, empty/null response_data, metadata variants, similarity edge cases
ops.append({"op": "new"})
ops.append({"op": "query", "client_present": False, "query_embedding": [0.1, 0.2], "limit": 5, "threshold": 0.3, "response_data": [{"id": "a"}]})
ops.append({"op": "new"})
ops.append({"op": "query", "client_present": True, "rpc_raises": True, "query_embedding": [0.1, 0.2], "limit": 5, "threshold": 0.3, "response_data": [{"id": "a"}]})
ops.append({"op": "query", "client_present": True, "query_embedding": [0.1], "limit": 3, "threshold": 0.45, "response_data": None})
ops.append({"op": "query", "client_present": True, "query_embedding": [0.1], "limit": 3, "threshold": 0.45, "response_data": []})
ops.append({
    "op": "query",
    "client_present": True,
    "query_embedding": [0.1, 0.2, 0.3, 0.4],
    "limit": 10,
    "threshold": 0.25,
    "response_data": [
        {"id": "row-1", "content": "hello", "metadata": {"collection": "experience", "k": 1}, "similarity": 0.912},
        {"id": "row-2", "content": "from json str", "metadata": "{\"b\":2,\"a\":\"ok\"}", "similarity": " 0.75 "},
        {"id": "row-3", "content": "bad json str", "metadata": "{not valid json", "similarity": 0},
        {"id": "row-4", "metadata": "123", "similarity": True},
        {"id": "row-5", "content": None, "metadata": None},
        {},
    ],
})
# Similarity failure in row 2 drops entire query result to []
ops.append({
    "op": "query",
    "client_present": True,
    "query_embedding": [0.1],
    "limit": 5,
    "threshold": 0.3,
    "response_data": [
        {"id": "ok-row", "content": "fine", "metadata": {}, "similarity": 0.9},
        {"id": "bad-sim", "content": "oops", "metadata": {}, "similarity": None},
    ],
})
ops.append({
    "op": "query",
    "client_present": True,
    "query_embedding": [0.1],
    "limit": 5,
    "threshold": 0.3,
    "response_data": [
        {"id": "bad-sim-str", "content": "oops", "metadata": {}, "similarity": "not_a_float"},
    ],
})

OUT.write_text("\n".join(json.dumps(o, separators=(",", ":"), ensure_ascii=False) for o in ops) + "\n", encoding="utf-8")
print(f"wrote {len(ops)} ops to {OUT}")

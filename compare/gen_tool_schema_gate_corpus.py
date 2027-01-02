"""Deterministic corpus generator for `tool_schema_gate` parity."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "tool_schema_gate.txt"


def _add(ops: list[dict], params: object, args: object) -> None:
    ops.append({
        "op": "validate",
        "params_json": json.dumps(params, separators=(",", ":"), ensure_ascii=False),
        "args_json": json.dumps(args, separators=(",", ":"), ensure_ascii=False),
    })


def main() -> None:
    ops: list[dict] = []

    # 1. Fail-closed top-level shape checks
    _add(ops, None, {})
    _add(ops, [], {})
    _add(ops, "object", {})
    _add(ops, {"type": "object"}, None)
    _add(ops, {"type": "object"}, [])
    _add(ops, {"type": "object"}, "hi")
    _add(ops, {"type": "array"}, {})
    _add(ops, {}, {})  # missing type -> None allowed!
    _add(ops, {"type": None}, {})

    # 2. Required & unexpected arguments (sorted lexically)
    base_schema = {
        "type": "object",
        "required": ["query", "limit"],
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            "score": {"type": "number", "minimum": 0.0, "maximum": 1.5},
            "strict": {"type": "boolean"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "meta": {
                "type": "object",
                "properties": {
                    "lang": {"type": "string"},
                    "retries": {"type": "integer", "minimum": 0},
                },
            },
        },
    }
    _add(ops, base_schema, {"query": "hello", "limit": 10})
    # Valid boolean args now succeed after #3224 fixed UB-109 (early return for declared == "boolean").
    _add(ops, base_schema, {"query": "hello", "limit": 10, "strict": True})
    _add(ops, base_schema, {"query": "hello", "limit": 10, "strict": False})
    _add(ops, base_schema, {"query": "বাংলা", "limit": 1, "score": 0, "tags": ["a", "b"], "meta": {"lang": "bn", "retries": 2}})
    _add(ops, base_schema, {"query": "x", "limit": 50, "score": 1.5, "tags": [], "meta": {}})
    _add(ops, base_schema, {})
    _add(ops, base_schema, {"query": "hi"})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "zeta": 1, "alpha": 2})

    # 3. Type checks + bool-not-int + float-not-integer + bounds
    _add(ops, base_schema, {"query": 123, "limit": 5})
    _add(ops, base_schema, {"query": "hi", "limit": True})
    _add(ops, base_schema, {"query": "hi", "limit": False})
    _add(ops, base_schema, {"query": "hi", "limit": 5.0})
    _add(ops, base_schema, {"query": "hi", "limit": "5"})
    _add(ops, base_schema, {"query": "hi", "limit": 0})
    _add(ops, base_schema, {"query": "hi", "limit": 51})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "score": True})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "score": -0.5})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "score": 2.0})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "strict": 1})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "tags": "not-list"})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "tags": ["ok", 42]})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "meta": "not-obj"})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "meta": {"lang": "en", "unknown": 1}})
    _add(ops, base_schema, {"query": "hi", "limit": 5, "meta": {"retries": -1}})

    # 4. Unsupported schema types
    for bad_t in [None, "null", "any", 42, True]:
        _add(ops, {"type": "object", "properties": {"x": {"type": bad_t}}}, {"x": 1})

    # 5. Exact boundaries: string chars (4000 / 4001), Bengali scalars (4000 chars = 12000 bytes <= 16000!),
    #    array items (32 / 33), nested object properties (16 / 17), payload bytes (around 16000 with pretty spaces!),
    #    depth (depth 4 ok, depth 5 rejected).
    _add(ops, {"type": "object", "properties": {"s": {"type": "string"}}}, {"s": "a" * 4000})
    _add(ops, {"type": "object", "properties": {"s": {"type": "string"}}}, {"s": "a" * 4001})
    _add(ops, {"type": "object", "properties": {"s": {"type": "string"}}}, {"s": "অ" * 4000})
    _add(ops, {"type": "object", "properties": {"s": {"type": "string"}}}, {"s": "অ" * 4001})
    _add(ops, {"type": "object", "properties": {"arr": {"type": "array", "items": {"type": "integer"}}}}, {"arr": list(range(32))})
    _add(ops, {"type": "object", "properties": {"arr": {"type": "array", "items": {"type": "integer"}}}}, {"arr": list(range(33))})
    _add(ops, {"type": "object", "properties": {"arr": {"type": "array"}}}, {"arr": [1, "mixed", True]})  # no items schema

    # Nested object properties: 16 ok, 17 rejected
    p16 = {f"k{i}": {"type": "integer"} for i in range(16)}
    p17 = {f"k{i}": {"type": "integer"} for i in range(17)}
    _add(ops, {"type": "object", "properties": {"o": {"type": "object", "properties": p16}}}, {"o": {f"k{i}": i for i in range(16)}})
    _add(ops, {"type": "object", "properties": {"o": {"type": "object", "properties": p17}}}, {"o": {f"k{i}": i for i in range(17)}})
    # Nested object WITHOUT `properties`: accepts arbitrary keys up to 16 (UB-110(d))
    _add(ops, {"type": "object", "properties": {"o": {"type": "object"}}}, {"o": {"anything": 1, "goes": [1, 2]}})
    # Top-level WITHOUT `properties`: rejects any key (UB-110(d))
    _add(ops, {"type": "object"}, {"anything": 1})
    # Top-level > 16 properties ALLOWED (UB-110(b))
    p20 = {f"k{i}": {"type": "integer"} for i in range(20)}
    _add(ops, {"type": "object", "properties": p20}, {f"k{i}": i for i in range(20)})

    # Payload byte boundary around 16,000 bytes (UB-110(c): includes `", "` and `": "` spaces!)
    # `{"a": "...", "b": "...", "c": "...", "d": "...", "e": "..."}`
    s5 = {"type": "object", "properties": {k: {"type": "string"} for k in ["a", "b", "c", "d", "e"]}}
    # Check exact serialized length for 16,000 vs 16,001 bytes
    # {"a": "<3900>", "b": "<3900>", "c": "<3900>", "d": "<3900>", "e": "<355>"}
    # Overhead of 5 keys with `json.dumps`: len('{"a": "", "b": "", "c": "", "d": "", "e": ""}') = 45
    _add(ops, s5, {"a": "x" * 3900, "b": "x" * 3900, "c": "x" * 3900, "d": "x" * 3900, "e": "x" * 355})  # exactly 16000!
    _add(ops, s5, {"a": "x" * 3900, "b": "x" * 3900, "c": "x" * 3900, "d": "x" * 3900, "e": "x" * 356})  # 16001 -> rejected!

    # Depth checks: depth 4 allowed, depth 5 rejected
    d4_schema = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {"type": "string"}}}}}}}
    _add(ops, d4_schema, {"a": {"b": {"c": "ok"}}})
    d5_schema = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {"type": "object", "properties": {"d": {"type": "string"}}}}}}}}}
    _add(ops, d5_schema, {"a": {"b": {"c": {"d": "too deep"}}}})
    # Array of object nesting depth
    arr_obj_schema = {"type": "object", "properties": {"a": {"type": "array", "items": {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {"type": "integer"}}}}}}}}
    _add(ops, arr_obj_schema, {"a": [{"b": {"c": 1}}]})

    # UB-109: bool bounds
    _add(ops, {"type": "object", "properties": {"x": {"type": "integer", "minimum": True}}}, {"x": 0})
    _add(ops, {"type": "object", "properties": {"x": {"type": "integer", "minimum": True}}}, {"x": 1})
    _add(ops, {"type": "object", "properties": {"x": {"type": "integer", "maximum": False}}}, {"x": 1})

    # UB-110(a): nested object ignores `required`
    _add(ops, {"type": "object", "properties": {"obj": {"type": "object", "required": ["must_have"], "properties": {"must_have": {"type": "string"}}}}}, {"obj": {}})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for obj in ops:
            fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ops)} ops to {OUT}")


if __name__ == "__main__":
    main()

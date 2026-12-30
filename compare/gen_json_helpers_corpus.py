#!/usr/bin/env python3
"""Generates compare/corpus/json_helpers.txt (deterministic, seed 20261230).

Format: see run_json_helpers_python.py. RAW values are canonical JSON from json.dumps
(ensure_ascii=False) and contain no `=` or TAB. MSG contains no raw TAB or newline.
"""
import json
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

MSG_PIECES = ["plain", " ", "\\\"", "\\\\", "\\n", "\\t", "\\r", "\\q", "\\u0001", "\\u001f",
              "\\u0008", "\\u000c", "\\u007f", "\\u0085", "\\u2028", "বাংলা", "🎉", "C:\\\\Users",
              "\\u00e9", "\\u1f600x", "end\\", "x"]
KEYS = ["id", "name", "detail", "success", "count", "items", "ok", "user", "id2"]
VALUES = ["123", "-5", "0", "true", "false", "null", "\"text\"", "\"বর্ণনা\"", "\"x\\ny\"",
          "[1, 2]", "{\"a\": 1}", "\"\"", "1.5", "\"quote\\\"d\""]


def rand_msg() -> str:
    return "".join(rng.choice(MSG_PIECES) for _ in range(rng.randint(0, 5)))


def rand_fields(max_n: int, allow_message: bool) -> list[str]:
    keys = KEYS + (["message"] if allow_message else [])
    return [f"{rng.choice(keys)}={rng.choice(VALUES)}" for _ in range(rng.randint(0, max_n))]


for _ in range(300):
    ops.append("err\t" + rand_msg())

for _ in range(700):
    # `message` extras are rare, so most cases reach the output path.
    allow = rng.random() < 0.08
    ops.append("\t".join(["ok", rand_msg()] + rand_fields(4, allow)))

for _ in range(300):
    ops.append("\t".join(["resp"] + rand_fields(4, True)))

# Hand-picked edge cases.
ops += [
    "ok\t",
    "ok\t\tsuccess=false",
    "ok\tdone\tsuccess=false",
    "ok\tdone\tid=1\tid=2",
    "ok\tdone\tmessage=\"x\"",
    "ok\t\tmessage=null",
    "ok\tসফল\tdetail=\"বর্ণনা\"",
    "ok\tx\tname=\"a\\nb\"",
    "err\t",
    "err\t\\u0001\\u001f\\u007f",
    "resp",

    "resp\tmessage=\"m\"\tsuccess=true",
    "resp\tid=1\tid=2\tname=\"n\"",
]

for op in ops:
    # RAW must be canonical JSON, so the Python side and the Blood side print the same bytes.
    print(op)

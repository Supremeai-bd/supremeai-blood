#!/usr/bin/env python3
"""Reference side of the json_helpers parity harness (upstream json_helpers.py, unchanged).

Script lines (TAB-separated; see json_helpers_harness.blood):
  err<TAB>MSG                  -> json_error(MSG)
  ok<TAB>MSG<TAB>KEY=RAW ...   -> json_success(MSG, **extras); `err` on TypeError (key `message`)
  resp<TAB>KEY=RAW ...         -> json_response(dict)
RAW is parsed with json.loads, and the value is passed on as a Python object.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from core_utils.json_helpers import json_error, json_response, json_success  # noqa: E402  (upstream)


def unesc(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            e = s[i + 1]
            if e == "n":
                out.append("\n")
            elif e == "t":
                out.append("\t")
            elif e == "\\":
                out.append("\\")
            elif e == '"':
                out.append('"')
            elif e == "u":
                out.append(chr(int(s[i + 2:i + 6], 16)))
                i += 6
                continue
            else:
                out.append(e)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        parts = line.split("\t")
        op = parts[0]
        try:
            if op == "err":
                out.append(json_error(unesc(parts[1])))
            elif op == "ok":
                msg = unesc(parts[1])
                extras: dict = {}
                for f in parts[2:]:
                    k, _, r = f.partition("=")
                    extras[k] = json.loads(r)
                out.append(json_success(msg, **extras))
            elif op == "resp":
                data: dict = {}
                for f in parts[1:]:
                    k, _, r = f.partition("=")
                    data[k] = json.loads(r)
                out.append(json_response(data))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

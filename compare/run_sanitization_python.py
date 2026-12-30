#!/usr/bin/env python3
"""Reference side of the sanitization parity harness.

Reads the operation script on stdin and writes one line per operation, in the same format as
`sanitization_harness.blood`. Imports the vendored upstream module unchanged.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

import sanitization as s  # noqa: E402  (vendored upstream module, stdlib-only)


def unesc(text: str) -> str:
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            d = text[i + 1]
            if d == "n":
                out.append("\n")
                i += 2
                continue
            if d == "t":
                out.append("\t")
                i += 2
                continue
            if d == "s":
                out.append(" ")
                i += 2
                continue
            if d == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(c)
        i += 1
    return "".join(out)


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")


def main() -> int:
    out = []
    for line in sys.stdin.read().split("\n"):
        if not line:
            continue
        op, _, rest = line.partition(" ")
        if op in ("redact", "diag"):
            out.append(esc(s.redact_secrets_in_text(unesc(rest))))
        elif op == "looks":
            out.append("true" if s.looks_like_secret_value(unesc(rest)) else "false")
        elif op == "mask":
            key, _, value = rest.partition("\t")
            out.append(esc(s.mask_secret_value(unesc(key), unesc(value))))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

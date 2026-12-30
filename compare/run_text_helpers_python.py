#!/usr/bin/env python3
"""Reference side of the text_helpers parity harness (upstream text_helpers.py, unchanged).

Script line: `OP<TAB>TEXT`. OP: `md` (strip_markdown_code_block), `strip` (str.strip),
`lines` (str.splitlines; `-` when empty, elements joined by `|`).
TEXT escapes: \\n \\r \\t \\v \\f \\\\ \\uHHHH. Raw UTF-8 characters are used as they are.
Output text is escaped the same way (see `esc`). The script is read as bytes and decoded as UTF-8,
so no newline translation happens (sys.stdin's text mode would translate \\r).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from core_utils.text_helpers import strip_markdown_code_block  # noqa: E402  (upstream, unchanged)

SIMPLE = {"\n": "\\n", "\r": "\\r", "\t": "\\t", "\x0b": "\\v", "\x0c": "\\f", "\\": "\\\\"}


def unesc(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            e = s[i + 1]
            if e == "n":
                out.append("\n")
            elif e == "r":
                out.append("\r")
            elif e == "t":
                out.append("\t")
            elif e == "v":
                out.append("\x0b")
            elif e == "f":
                out.append("\x0c")
            elif e == "\\":
                out.append("\\")
            elif e == "u":
                out.append(chr(int(s[i + 2:i + 6], 16)))
                i += 6
                continue
            elif e == "U":
                out.append(chr(int(s[i + 2:i + 10], 16)))
                i += 10
                continue
            else:
                out.append(e)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def esc(s: str) -> str:
    out = []
    for ch in s:
        cp = ord(ch)
        if ch in SIMPLE:
            out.append(SIMPLE[ch])
        elif cp < 0x20 or 0x7F <= cp <= 0x9F or cp in (0x2028, 0x2029):
            out.append("\\u%04x" % cp)
        else:
            out.append(ch)
    return "".join(out)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    for raw in text.split("\n"):
        if not raw:
            continue
        op, _, arg = raw.partition("\t")
        try:
            s = unesc(arg)
            if op == "md":
                out.append(esc(strip_markdown_code_block(s)))
            elif op == "strip":
                out.append(esc(s.strip()))
            elif op == "lines":
                parts = s.splitlines()
                out.append("-" if not parts else "|".join(esc(p) for p in parts))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

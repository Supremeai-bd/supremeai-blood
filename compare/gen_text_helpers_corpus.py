#!/usr/bin/env python3
"""Generates the text_helpers parity corpus (deterministic, seed 20261230).

Output goes to stdout. CI writes it to build/corpus_text_helpers.txt, so it is not committed.

Parts:
1. Full sweep: every BMP code point except surrogates, as `strip` and as `lines`, so the
   whitespace and line-boundary sets are checked against CPython for all of the BMP.
2. Sampled code points from the supplementary planes.
3. Random fenced-markdown texts built from pieces that hit every branch.
Escapes use only `\\uHHHH` (4 hex digits), so the script is always valid for the harness.
"""
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

BMP = [c for c in range(0x10000) if not (0xD800 <= c <= 0xDFFF)]
for c in BMP:
    ops.append(f"strip\t\\u{c:04x}")
    ops.append(f"lines\ta\\u{c:04x}b")

SUPP = [0x10000, 0x1F600, 0x10FFFF, 0x1D11E, 0xE0001, 0x10410, 0x20000]
for c in SUPP:
    ops.append(f"strip\t\\U{c:08x}")
    ops.append(f"lines\tx\\U{c:08x}\\U{c:08x}y")

PIECES = ["```", "```python", "```\\n", "x = 1", "print(1)", "\\n", "\\r\\n", "\\r", "\\t", " ",
          "\\u00a0", "\\u2028", "\\u0085", "\\u001c", "\\u000b", "\\u000c", "\\u3000", "\\u00e9",
          "\\U0001f600", "\\\\", "`", "``", "\\u2029", "\\u0000", "\\u007f", "\\u009f", "\\u1680"]
for _ in range(3000):
    n = rng.randint(0, 9)
    body = "".join(rng.choice(PIECES) for _ in range(n))
    prefix = rng.choice(["", "```\\n", "  ```python\\n", "\\n```\\n", "```\\r\\n", "\\u00a0```\\n"])
    text = prefix + body
    ops.append(f"md\t{text}")
    ops.append(f"strip\t{text}")
    ops.append(f"lines\t{text}")

# Hand-picked fence cases: outer blank lines, single fence line, fence only inside text.
for text in ["```", "```\\n```", "```\\nx\\n```", "```python\\nprint(1)\\n```\\n",
             "  ```\\nx\\n  ```  ", "```\\nx\\n```\\n\\n", "x\\n```", "```\\r\\nx\\r\\n```",
             "```\\n\\u2028```", "```\\n```\\n```", "\\u3000```\\nq\\n```\\u3000", "",
             "\\u2028", "\\n\\n", "a\\r", "a\\r\\nb", "a\\u0085b", "a\\u001cb\\u001dc\\u001ed"]:
    ops.append(f"md\t{text}")
    ops.append(f"strip\t{text}")
    ops.append(f"lines\t{text}")

for op in ops:
    print(op)

#!/usr/bin/env python3
"""Reference side of the dynamic_llm_router tombstone harness (upstream file, unchanged)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from gateway_retired import dynamic_llm_router as dr  # noqa: E402  (upstream, unchanged)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        op = line.split("\t")[0]
        try:
            if op == "get_router":
                dr.get_router()
            elif op == "new":
                dr.DynamicLLMRouter()
            out.append("ok")
        except RuntimeError:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

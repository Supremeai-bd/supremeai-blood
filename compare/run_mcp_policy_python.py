#!/usr/bin/env python3
"""Reference side of the mcp_policy parity harness (upstream mcp_policy.py, unchanged).

Script lines (one output line each):
  eval PROVIDER ACTION            -> `DECISION RISK`
  tool TOOL                       -> `DECISION RISK` (evaluate_tool)
  allowed TOOL                    -> `true` / `false` (is_tool_allowed)
  grant SCOPE_TYPE SCOPE_VALUE TOOL EFFECT PRIORITY  -> `grant` (adds to the grant list)
  clear                           -> `clear` (empties the grant list)
  dyn TOOL ROLE CLIENT            -> `DECISION RISK` (evaluate_tool_with_dynamic_policy, grants passed in)
`-` in ROLE/CLIENT means an empty value. Any exception prints `err`.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from core.mcp_runtime import mcp_policy as mp  # noqa: E402  (upstream, unchanged)



def opt(s: str) -> str:
    return "" if s == "-" else s


def main() -> int:
    grants: list[tuple[str, str, str, str, int]] = []
    out: list[str] = []
    for raw in sys.stdin.read().split("\n"):
        if not raw:
            continue
        f = raw.split(" ")
        try:
            if f[0] == "eval":
                d, r = mp.PolicyEngine().evaluate(f[1], f[2])
                out.append(f"{d} {r}")
            elif f[0] == "tool":
                d, r = mp.evaluate_tool(f[1])
                out.append(f"{d} {r}")
            elif f[0] == "allowed":
                out.append("true" if mp.is_tool_allowed(f[1]) else "false")
            elif f[0] == "grant":
                grants.append((f[1], f[2], f[3], f[4], int(f[5])))
                out.append("grant")
            elif f[0] == "clear":
                grants.clear()
                out.append("clear")
            elif f[0] == "dyn":
                d, r = mp.evaluate_tool_with_dynamic_policy(
                    f[1], role=opt(f[2]), client_id=opt(f[3]), grants=list(grants)
                )
                out.append(f"{d} {r}")
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

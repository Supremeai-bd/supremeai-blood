#!/usr/bin/env python3
"""Reference side of the mcp_allowlist parity harness (upstream mcp_allowlist.py, unchanged).

Script lines (one output line each):
  env KEY VALUE                 -> `env`   (sets os.environ; VALUE `-` means empty)
  show NAME                     -> `COMMAND|ARGS|ENV|PATHS|TOOLS` or `unknown`
  validate NAME                 -> `allowed TOOLS` or `denied`
  check NAME REQ1,REQ2          -> `allowed` / `denied DENIED` (REQ `-` means empty list)
Lists print comma-separated, `-` when empty.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from core.mcp_runtime import mcp_allowlist as ma  # noqa: E402  (upstream, unchanged)


def lst(xs) -> str:
    return ",".join(xs) if xs else "-"


def main() -> int:
    out: list[str] = []
    for raw in sys.stdin.read().split("\n"):
        if not raw:
            continue
        f = raw.split(" ")
        try:
            if f[0] == "env":
                os.environ[f[1]] = "" if f[2] == "-" else f[2]
                out.append("env")
            elif f[0] == "show":
                s = ma.get_mcp_servers().get(f[1])
                if s is None:
                    out.append("unknown")
                else:
                    env = ";".join(f"{k}={v}" for k, v in s.get("env", {}).items()) or "-"
                    out.append("|".join([s["command"], lst(s["args"]), env, lst(s["allowed_paths"]), lst(s["allowed_tools"])]))
            elif f[0] == "validate":
                info = ma.MCPAllowlist.validate_server(f[1])
                out.append(f"allowed {lst(info['tools'])}" if info["allowed"] else "denied")
            elif f[0] == "check":
                req = [] if f[2] == "-" else f[2].split(",")
                r = ma.MCPAllowlist.allowed_tools(f[1], req)
                out.append("allowed" if r["allowed"] else f"denied {lst(r['denied'])}")
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

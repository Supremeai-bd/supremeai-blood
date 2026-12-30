#!/usr/bin/env python3
"""Reference side of the rate-limit parity harness (in-memory SlidingWindowLimiter, upstream unchanged).

Script lines:
  cfg WINDOW_S MAX_REQUESTS MAX_KEYS   new limiter (an invalid config makes later checks `err`)
  check NOW KEY                        prints `allow REMAINING RESET RETRY` / `deny ...`, RETRY `-` when none
Any exception prints `err`.
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python_fixed"))

from rl_fixed_pkg.rate_limit_fixed import SlidingWindowLimiter  # noqa: E402  FIXED (UB-008, UB-011)

_now = [0]


def clock() -> int:
    return _now[0]


async def main_async(lines: list[str]) -> list[str]:
    out: list[str] = []
    limiter = None
    for raw in lines:
        if not raw:
            continue
        f = raw.split(" ")
        if f[0] == "cfg":
            try:
                limiter = SlidingWindowLimiter(int(f[1]), int(f[2]), max_keys=int(f[3]), clock=clock)
                out.append("cfg")
            except Exception:
                limiter = None
                out.append("err")
            continue
        if f[0] == "check":
            if limiter is None:
                out.append("err")
                continue
            _now[0] = int(f[1])
            try:
                d = await limiter.check(f[2])
                tag = "allow" if d.allowed else "deny"
                retry = "-" if d.retry_after_s is None else str(d.retry_after_s)
                out.append(f"{tag} {d.remaining} {d.reset_epoch} {retry}")
            except Exception:
                out.append("err")
    return out


def main() -> int:
    lines = sys.stdin.read().split("\n")
    out = asyncio.run(main_async(lines))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

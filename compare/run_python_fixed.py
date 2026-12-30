#!/usr/bin/env python3
"""FIXED-variant side (reference/python_fixed). Reference side of the parity harness: drives the vendored Python CircuitBreaker from a script.

Reads the operation script on stdin and writes one output line per operation, in the same format
as `harness.blood`. The monotonic clock is replaced by the script's `NOW` field so runs are deterministic.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python_fixed"))

import circuit_breaker_fixed as cbm  # noqa: E402  FIXED variant (UB-001, UB-002)

_clock = [0]
time.monotonic = lambda: float(_clock[0])


def main() -> int:
    breaker = None
    out: list[str] = []
    for raw in sys.stdin.read().splitlines():
        line = raw.strip()
        if not line:
            continue
        f = line.split(" ")
        op = f[0]
        if op == "cfg":
            breaker = cbm.CircuitBreaker(
                failure_threshold=int(f[1]), cooldown_s=float(f[2]), half_open_max=int(f[3])
            )
            out.append("cfg")
            continue
        _clock[0] = int(f[1])
        if op == "allow":
            out.append("true" if breaker.allow(f[2]) else "false")
        elif op == "ok":
            breaker.record_success(f[2])
            out.append("ok")
        elif op == "fail":
            breaker.record_failure(f[2])
            out.append("fail")
        elif op == "state":
            out.append("state " + breaker.state_of(f[2]).value)
        elif op == "reset":
            if f[2] == "*":
                breaker.reset()
            else:
                breaker.reset(f[2])
            out.append("reset")
        elif op == "snap":
            snap = breaker.snapshot()
            out.append("snap" + "".join(f" {p}:{snap[p]['state']}:{snap[p]['failures']}" for p in sorted(snap)))
        else:
            print(f"unknown op: {op}", file=sys.stderr)
            return 2
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Reference side of the model_horizon parity harness (upstream model_horizon.py, unchanged).

Script lines (one output line each; any exception prints `err`):
  get MODEL                  -> `ID|PROVIDER|CUTOFF|FREEZE|STATUS|SUCCESSOR|RETIRED_ON` or `unknown` (`-` = None)
  days MODEL DATE            -> drift_days(as_of=DATE)  (unknown model -> err)
  stale MODEL DATE           -> is_cutoff_stale(as_of=DATE) as true/false (unknown model -> err)
  intercept MODEL DATE       -> `KIND|DETAIL|SUCCESSOR` (`-` = None)
DATE is YYYY-MM-DD, parsed with date.fromisoformat (an invalid date -> err).
"""
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from gateway_pkg import model_horizon as mh  # noqa: E402  (upstream, unchanged)


def dash(x) -> str:
    return "-" if x is None else str(x)


def main() -> int:
    reg = mh.ModelHorizonRegistry()
    out: list[str] = []
    for raw in sys.stdin.read().split("\n"):
        if not raw:
            continue
        f = raw.split(" ")
        try:
            if f[0] == "get":
                m = reg.get(f[1])
                if m is None:
                    out.append("unknown")
                else:
                    out.append("|".join([m.model_id, m.provider, str(m.official_cutoff), str(m.training_freeze),
                                         m.status, dash(m.successor), dash(m.retired_on)]))
            elif f[0] == "days":
                m = reg.get(f[1])
                if m is None:
                    raise KeyError(f[1])
                out.append(str(m.drift_days(date.fromisoformat(f[2]))))
            elif f[0] == "stale":
                m = reg.get(f[1])
                if m is None:
                    raise KeyError(f[1])
                out.append("true" if m.is_cutoff_stale(date.fromisoformat(f[2])) else "false")
            elif f[0] == "intercept":
                ev = reg.intercept(f[1], date.fromisoformat(f[2]))
                out.append("|".join([ev.kind, ev.detail, dash(ev.successor)]))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

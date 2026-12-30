#!/usr/bin/env python3
"""Reference side of the correlation parity harness (upstream correlation.py, unchanged).

Script lines are described in correlation_harness.blood. The only change on the Python side is that
the uuid module used by the default request id is replaced with a fake whose hex is the injected
fresh id padded with zeros. Then `req-<fresh>` is the same value on both sides.
"""
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from adaptive_pkg import correlation as corr  # noqa: E402  (upstream, unchanged)

FIELDS = ["task_id", "job_id", "deployment_id", "resource_id", "capability_id", "audit_id",
          "user_id", "tenant_id"]


class _FakeUUID:
    fresh = ""

    @staticmethod
    def uuid4():
        return SimpleNamespace(hex=_FakeUUID.fresh + "0" * 16)


corr.uuid = _FakeUUID  # the default request id factory looks up `uuid` at call time


def kwargs_of(parts):
    d = {}
    for f in parts:
        k, _, v = f.partition("=")
        d[k] = v
    return d


def dump(c) -> str:
    out = [f"request_id={c.request_id}"]
    for name in FIELDS:
        v = getattr(c, name)
        if v is not None:
            out.append(f"{name}={v}")
    return "|".join(out)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        parts = line.split("\t")
        op = parts[0]
        try:
            if op == "cur":
                _FakeUUID.fresh = parts[1]
                out.append(dump(corr.current_correlation()))
            elif op == "new":
                out.append(dump(corr.new_correlation_context(**kwargs_of(parts[1:]))))
            elif op == "bind":
                corr.bind_correlation(corr.CorrelationContext(**kwargs_of(parts[1:])))
                out.append("ok")
            elif op == "child":
                out.append(dump(corr.current_correlation().child(**kwargs_of(parts[1:]))))
            elif op == "headers":
                h = corr.current_correlation().as_headers()
                out.append("|".join(f"{k}={v}" for k, v in h.items()))
            elif op == "dump":
                out.append(dump(corr.current_correlation()))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

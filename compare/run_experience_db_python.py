#!/usr/bin/env python3
"""Reference side of the experience_db parity harness (upstream adaptive_engine/experience_db.py, unchanged).

The real `ExperienceDatabase` runs on a real SQLite file in a temporary directory (not ":memory:": upstream opens a new
connection per call, so an in-memory database would lose its table). Stubbed, not under test in this slice:
- `core.degraded_mode.sqlite_fallback_allowed`: False (the store is degraded when no db_path is given).
- `core.monitoring.logging_config.logger`: silent (stdout carries only the parity output).
- `ExperienceDatabase._embed`: returns None. There is no encoder and no pgvector in the parity run, so there is no
  vector space: the vector upsert and the learning-loop promotion are never reached, and `find_similar` returns [].
- The wall clock: every record in the corpus passes a timestamp (upstream uses `datetime.now` when it is empty).

Script lines are TAB-separated; "~" = None; "-" = empty list. One output line per op. See experience_db_harness.blood.
"""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "reference", "python")
sys.path.insert(0, REF)


class _Quiet:
    def __getattr__(self, name):
        return lambda *a, **k: None


_core = types.ModuleType("core")
_core.__path__ = []
_degraded = types.ModuleType("core.degraded_mode")
_degraded.sqlite_fallback_allowed = lambda name: False
_mon = types.ModuleType("core.monitoring")
_mon.__path__ = []
_log = types.ModuleType("core.monitoring.logging_config")
_log.logger = _Quiet()
sys.modules["core"] = _core
sys.modules["core.degraded_mode"] = _degraded
sys.modules["core.monitoring"] = _mon
sys.modules["core.monitoring.logging_config"] = _log

_ae = types.ModuleType("adaptive_engine")
_ae.__path__ = [os.path.join(REF, "adaptive_engine")]
sys.modules["adaptive_engine"] = _ae

import adaptive_engine.experience_db as ED  # noqa: E402  (upstream, unchanged)

ED.ExperienceDatabase._embed = lambda self, text: None

DB = {"db": None, "dir": None}


def opt(s):
    return None if s == "~" else s


def lst(s):
    return [] if s == "-" else s.split(",")


def pairs(s):
    out = {}
    if s == "-":
        return out
    for part in s.split(","):
        k, v = part.split("=", 1)
        out[k] = v
    return out


def fmt_pairs(d):
    return ",".join(f"{k}={v}" for k, v in d.items()) or "-"


def fmt_list(v):
    return ",".join(v) or "-"


def fmt_text(v):
    return "~" if v is None else v


def fmt_exp(e):
    return "|".join([
        str(e.id), e.timestamp, e.user_id, e.request, fmt_pairs(e.context), e.action_taken, e.result,
        fmt_text(e.error_message), fmt_text(e.user_feedback), fmt_text(e.generated_code),
        fmt_text(e.deployment_logs), fmt_list(e.what_worked), fmt_list(e.what_failed),
        fmt_list(e.suggested_improvements),
    ])


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    out = []
    if DB["dir"] is None:
        DB["dir"] = tempfile.mkdtemp(prefix="expdb-")
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        if op == "new":
            path = os.path.join(DB["dir"], "exp.db")
            if os.path.exists(path):
                os.remove(path)
            DB["db"] = ED.ExperienceDatabase(path)
            out.append("new")
        elif op == "newdeg":
            DB["db"] = ED.ExperienceDatabase(None)
            out.append("newdeg")
        elif op == "newmem":
            DB["db"] = ED.ExperienceDatabase(":memory:")
            out.append("newmem")
        elif op == "record":
            exp = ED.Experience(
                user_id=f[1], request=f[2], context=pairs(f[3]), action_taken=f[4], result=f[5],
                error_message=opt(f[6]), user_feedback=opt(f[7]), generated_code=opt(f[8]),
                deployment_logs=opt(f[9]), what_worked=lst(f[10]), what_failed=lst(f[11]),
                suggested_improvements=lst(f[12]), timestamp=f[13],
            )
            try:
                out.append(str(DB["db"].record_experience(exp)))
            except Exception:
                out.append("error")
        elif op == "get":
            try:
                rows = DB["db"].get_experiences(limit=int(f[1]))
                out.append(";".join(fmt_exp(e) for e in rows) or "-")
            except Exception:
                out.append("error")
        elif op == "find":
            hits = DB["db"].find_similar(f[1], limit=int(f[2]), threshold=0.85)
            out.append(";".join(str(h) for h in hits) or "-")
        else:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

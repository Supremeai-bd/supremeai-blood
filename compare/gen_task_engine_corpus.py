#!/usr/bin/env python3
"""Generates compare/corpus/task_engine.txt: operations for the task_engine port.

Deterministic (fixed seed). Rules that keep the comparison well-defined:
- The clock strictly increases before every `submit` (ties in `created_at` would make the SQLite order undefined).
- Task ids are unique. Correlation keys are not prefixes of each other; no value contains `,` `=` `;` or `|`.
- Scopes are plain (not dict form). Goals and texts are plain words.
- Most transitions follow the happy-path table (a shadow state is kept here, so the retry and time-limit paths run);
  some are random, so illegal and terminal cases run too.
"""
import random
import sys

SEED = 20261231
N = 520
rng = random.Random(SEED)

STATES = ["RECEIVED", "UNDERSTANDING", "PLANNING", "CAPABILITY_CHECK", "RESOURCE_CHECK", "PREPARING", "EXECUTING",
          "VERIFYING", "REPAIRING", "DELIVERING", "COMPLETED", "FAILED", "ESCALATED", "CANCELLED"]
# Shadow copy of the happy-path table (only used to pick plausible targets; the port decides the real outcome).
HAPPY = {
    "RECEIVED": ["UNDERSTANDING", "CANCELLED", "FAILED"],
    "UNDERSTANDING": ["PLANNING", "FAILED", "CANCELLED"],
    "PLANNING": ["CAPABILITY_CHECK", "FAILED", "CANCELLED"],
    "CAPABILITY_CHECK": ["RESOURCE_CHECK", "REPAIRING", "FAILED"],
    "RESOURCE_CHECK": ["PREPARING", "FAILED", "CANCELLED"],
    "PREPARING": ["EXECUTING", "FAILED", "CANCELLED"],
    "EXECUTING": ["VERIFYING", "REPAIRING", "FAILED"],
    "VERIFYING": ["DELIVERING", "REPAIRING", "FAILED"],
    "REPAIRING": ["EXECUTING", "FAILED", "ESCALATED"],
    "DELIVERING": ["COMPLETED", "FAILED"],
    "FAILED": ["REPAIRING", "ESCALATED", "CANCELLED"],
    "ESCALATED": ["REPAIRING", "CANCELLED", "COMPLETED"],
    "COMPLETED": [],
    "CANCELLED": [],
}
OWNERS = ["USER", "ADMIN", "SYSTEM"]
TENANTS = ["t-acme", "t-beta"]
RISKS = ["safe", "low", "medium", "high"]
ERRORS = ["~", "~", "~", "boom", "net_down"]
CORR_KEYS = ["span", "req", "trace"]
STEPS = ["fetch", "build", "test", "ship"]
ARTS = ["log", "patch", "report"]
TEXTS = ["ok", "done", "partial", "verified"]
GOALS = ["build it", "fix bug", "sync data", "rotate keys"]

shadow = {}  # task id -> shadow state


def pick(pool):
    return pool[rng.randrange(len(pool))]


def submit_line(counter):
    tid = f"task-{counter:016x}"
    corr = ",".join(f"{k}=c{rng.randint(1, 99)}" for k in sorted(rng.sample(CORR_KEYS, rng.randint(0, 2)))) or "-"
    shadow[tid] = "RECEIVED"
    line = "\t".join([
        "submit", tid, pick(GOALS), pick(OWNERS), "USER_WORKSPACE", pick(["cli", "api", "cron"]),
        pick(TENANTS + ["~"]), pick(RISKS), str(rng.randint(0, 3)), str(pick([8, 30, 120, 1800])),
    ])
    return tid, line, corr


def main():
    ops = ["clock\t0", "new"]
    sec = 0
    counter = 0
    ids = []
    ops.append("ctx\tAUD-1\tspan=s1")
    for _ in range(N):
        r = rng.random()
        if r < 0.12:
            sec += rng.randint(1, 60)
            ops.append(f"clock\t{sec}")
            counter += 1
            # a fresh context before each submit (audit id and headers)
            ops.append(f"ctx\tAUD-{rng.randint(1, 9)}\t{','.join(f'{k}=c{rng.randint(1, 99)}' for k in sorted(rng.sample(CORR_KEYS, rng.randint(0, 2)))) or '-'}")
            tid, line, _corr = submit_line(counter)
            ids.append(tid)
            ops.append(line)
        elif r < 0.55:
            sec += rng.randint(0, 40)
            ops.append(f"clock\t{sec}")
            if not ids:
                continue
            tid = pick(ids) if rng.random() < 0.94 else "task-ffffffffffffffff"
            cur = shadow.get(tid, "RECEIVED")
            if rng.random() < 0.8 and HAPPY.get(cur):
                target = pick(HAPPY[cur])
            else:
                target = pick(STATES)
            if target in ("REPAIRING",) and rng.random() < 0.5:
                target = "EXECUTING"  # exercises the retry path
            shadow[tid] = target
            err = pick(ERRORS)
            ops.append(f"transition\t{tid}\t{target}\t{err}")
        elif r < 0.62:
            sec += rng.randint(0, 40)
            ops.append(f"clock\t{sec}")
            if ids:
                ops.append(f"cancel\t{pick(ids)}\t{pick(['~', 'user asked', 'timeout'])}")
        elif r < 0.68:
            if ids:
                steps = ",".join(rng.sample(STEPS, rng.randint(1, 3)))
                ops.append(f"plan\t{pick(ids) if rng.random() < 0.9 else 'task-ffffffffffffffff'}\t{steps}")
        elif r < 0.74:
            if ids:
                ops.append(f"artifact\t{pick(ids) if rng.random() < 0.9 else 'task-ffffffffffffffff'}\t{pick(ARTS)}")
        elif r < 0.78:
            if ids:
                ops.append(f"verify\t{pick(ids) if rng.random() < 0.9 else 'task-ffffffffffffffff'}\t{pick(TEXTS)}")
        elif r < 0.82:
            if ids:
                target = pick(ids) if rng.random() < 0.9 else "task-ffffffffffffffff"
                ops.append(f"deliver\t{target}\t{pick(TEXTS)}")
                shadow[target] = "COMPLETED"
        elif r < 0.9:
            ops.append(f"get\t{pick(ids) if ids and rng.random() < 0.9 else 'task-ffffffffffffffff'}")
        elif r < 0.98:
            st = pick(["~", "~", "RECEIVED", "EXECUTING", "COMPLETED"])
            ow = pick(["~", "~", "USER", "ADMIN"])
            tn = pick(["~", "~", "t-acme"])
            lim = pick(["0", "1", "3", "10", "-1"])
            ops.append(f"list\t{st}\t{ow}\t{tn}\t{lim}")
        else:
            ops.append("new")
            ids = []
            shadow.clear()
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

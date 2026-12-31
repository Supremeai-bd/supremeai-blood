#!/usr/bin/env python3
"""Generates compare/corpus/deployment_tracker.txt: operations for the deployment_tracker port.

Deterministic (fixed seed). Rules that keep the comparison well-defined:
- The clock strictly increases before every `start`, so `created_at` never ties (SQLite's order for ties is undefined).
- Ids are unique (a duplicate id is a primary-key IntegrityError, out of this slice).
- Correlation keys are not prefixes of each other; no value contains `,`, `=`, `@`, `;` or `|`.
- Statuses are the canonical vocabulary; finish may move any record to any status (the upstream does not check).
"""
import random
import sys

SEED = 20261231
N = 420
rng = random.Random(SEED)

RESOURCES = ["res-a", "res-b", "res-c"]
REPOS = ["repo-x", "repo-y"]
ENVS = ["production", "staging", "preview"]
TRIGGERS = ["system", "ci", "admin"]
COMMITS = ["c0ffee1", "c0ffee2", "deadbeef", "abc1234"]
STATUSES = ["pending", "building", "in_progress", "deploying", "health_checking", "testing", "switching",
            "active", "succeeded", "success", "failed", "rolling_back", "rolled_back", "superseded"]
HEALTH = ["healthy", "degraded", "~"]
ROLLBACK = ["~", "rolled_back_ok", "rollback_failed"]
CORR_KEYS = ["ci", "pr", "ticket", "build"]
ART_NAMES = ["image", "bundle", "sbom"]


def pick(pool):
    return pool[rng.randrange(len(pool))]


def maybe(value, p_none=0.3):
    return "~" if rng.random() < p_none else value


def correlation():
    if rng.random() < 0.4:
        return "-"
    keys = rng.sample(CORR_KEYS, rng.randint(1, 3))
    return ",".join(f"{k}=v{rng.randint(1, 999)}" for k in sorted(keys))


def artifacts():
    if rng.random() < 0.5:
        return "-"
    return ",".join(f"{pick(ART_NAMES)}@img-{rng.randint(1, 99)}" for _ in range(rng.randint(1, 2)))


def main():
    ops = ["clock\t0", "new"]
    sec = 0
    counter = 0
    ids = []
    for _ in range(N):
        r = rng.random()
        if r < 0.45:
            # start: strictly later clock, unique id
            sec += rng.randint(1, 100)
            counter += 1
            dep = f"dep-{counter:016x}"
            ids.append(dep)
            ops.append(f"clock\t{sec}")
            ops.append("\t".join([
                "start", dep, pick(RESOURCES), pick(REPOS), maybe(pick(COMMITS), 0.2), maybe(f"sha256-{rng.randint(1, 9)}", 0.5),
                pick(ENVS), pick(TRIGGERS), correlation(),
            ]))
        elif r < 0.7:
            sec += rng.randint(0, 50)
            ops.append(f"clock\t{sec}")
            target = pick(ids) if ids and rng.random() < 0.92 else "dep-ffffffffffffffff"
            ops.append("\t".join([
                "finish", target, pick(STATUSES), pick(HEALTH), pick(ROLLBACK), artifacts(),
            ]))
        elif r < 0.8:
            target = pick(ids) if ids and rng.random() < 0.9 else "dep-ffffffffffffffff"
            ops.append(f"get\t{target}")
        elif r < 0.88:
            ops.append(f"by_resource\t{pick(RESOURCES)}\t{pick(['0', '1', '2', '3', '20', '-1'])}")
        elif r < 0.94:
            ops.append(f"by_commit\t{pick(COMMITS)}")
        elif r < 0.99:
            ops.append(f"trace\t{pick(COMMITS)}")
        else:
            ops.append("new")
            ids = []
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generates compare/corpus/tower_authz.txt (deterministic, seed 20261230).

ASCII names only: Python strip()/lower() and Blood trim()/lower() differ on non-ASCII text.
Also writes compare/corpus/dynamic_llm_router.txt (tombstone ops).
"""
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

IDS = ["acme", "t2", "ghost-x", "Acme", "t 3"]
STATUSES = ["active", "active", "suspended", ""]
CATS = ["github", "slack", "render", "fs", "GitHub", "-"]
OWNERS = ["acme", " acme ", "t2", "*", "", "ghost-x", "t 3", "Acme"]
TOOLS = ["github_create_pr", "Slack_post", "render_deploy", "fs", "_x", "", "  github_x  ",
         "unknown_tool", "github", "GITHUB_Read", "fs_read_text", "t_1", "*_x"]

for _ in range(14):
    cats = ",".join(rng.sample(CATS[:5], rng.randint(0, 3))) or "-"
    ops.append("\t".join(["tenant", rng.choice(IDS), rng.choice(STATUSES), cats]))

for _ in range(500):
    r = rng.random()
    if r < 0.08:
        cats = ",".join(rng.sample(CATS[:5], rng.randint(0, 3))) or "-"
        ops.append("\t".join(["tenant", rng.choice(IDS), rng.choice(STATUSES), cats]))
    elif r < 0.9:
        ops.append("\t".join(["authz", rng.choice(OWNERS), rng.choice(TOOLS)]))
    else:
        ops.append("\t".join(["category", rng.choice(TOOLS)]))

ops += ["authz\t\t", "authz\tacme\t", "category\t", "authz\t*\tgithub_x", "tenant\tacme\tactive\tfs"]
ops += ["authz\tacme\tfs_read", "authz\tacme\tgithub_x"]

with open("compare/corpus/tower_authz.txt", "w") as fh:
    fh.write("\n".join(ops) + "\n")

with open("compare/corpus/dynamic_llm_router.txt", "w") as fh:
    fh.write("get_router\nnew\nget_router\tx\nnew\tcfg\n")
print(len(ops))

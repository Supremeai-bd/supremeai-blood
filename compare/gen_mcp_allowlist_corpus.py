#!/usr/bin/env python3
"""Generates compare/corpus/mcp_allowlist.txt (deterministic, seed 20261230).

MCP_ALLOWED_DIR is always set by the corpus, because the Python default (os.getcwd()) is not
reproducible on the Blood side. Values are simple (no spaces, commas, `|`, `;` or `=`).
"""
import os
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

SERVERS = ["github-reader", "github", "filesystem", "slack", "unknown"]
TOOLS = ["issue_read", "get_file_contents", "search_repositories", "issue_write", "read_text_file",
         "read_file", "write_file", "list_directory", "create_issue", "delete_repo", "-"]
VALUES = ["tok_a", "tok_b", "-", "ro", "/ws/one", "/ws/two"]

for _ in range(80):
    ops.append(f"env GITHUB_READONLY_TOKEN {rng.choice(VALUES)}")
    ops.append(f"env GITHUB_TOKEN {rng.choice(VALUES)}")
    ops.append(f"env MCP_ALLOWED_DIR {rng.choice(VALUES[4:])}")
    for s in SERVERS:
        ops.append(f"show {s}")
        ops.append(f"validate {s}")
    for _ in range(6):
        req = rng.sample(TOOLS, rng.randint(0, 3))
        req = ["-"] if not req else req
        if req == ["-"]:
            req_arg = "-"
        else:
            req_arg = ",".join(t for t in req if t != "-") or "-"
        ops.append(f"check {rng.choice(SERVERS)} {req_arg}")

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus", "mcp_allowlist.txt")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")
print(f"wrote {out}: {len(ops)} ops")

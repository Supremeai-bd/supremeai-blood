#!/usr/bin/env python3
"""Generates the mcp_policy parity corpus (deterministic, seed 20261230).

Output: compare/corpus/mcp_policy.txt. Ops are documented in compare/run_mcp_policy_python.py.
Blocks:
  1. eval  for every provider x action from the schema, the keyword list, and a vocabulary.
  2. tool  for every tool in the schema, plus unknown tool names.
  3. allowed for every tool.
  4. dynamic overlay blocks: clear, random grants (with priority ties), then dyn queries.
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from core.mcp_runtime import mcp_policy_schema_generated as g  # noqa: E402

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

tools = list(g.TOOL_PROVIDER_ACTION.keys())
providers = set(g.PROVIDER_RULES.keys()) | {
    "system", "health", "memory", "mesh", "contacts", "browser", "tower", "fs", "task",
    "agent_tools", "mcp_tools", "unknown", "bogus",
}
actions = set(g.READ_ONLY_KEYWORDS) | {"getaway", "list_deploys", "live_query", "reopen", "status_check", "sendmail", "x_read_y", "fill", "submit"}
for prov_actions in g.PROVIDER_RULES.values():
    actions |= set(prov_actions["actions"].keys())
for prov, act in g.TOOL_PROVIDER_ACTION.values():
    actions.add(act)
    providers.add(prov)
actions |= {"create", "add", "store", "save", "record", "remember", "ingest", "confirm", "reject", "clear", "drop",
            "dispatch", "release", "renew", "send", "inbox", "ack", "subscribe", "resolve", "click", "type",
            "screenshot", "inspect", "extract", "invoke", "describe", "catalog", "write", "update", "delete",
            "execute", "execute_code", "sandbox_execute", "commit", "push", "merge_pr", "create_pr", "update_pr"}

for p in sorted(providers):
    for a in sorted(actions):
        ops.append(f"eval {p} {a}")

for t in tools + ["nonexistent_tool", "bogus.tool"]:
    ops.append(f"tool {t}")
for t in tools:
    ops.append(f"allowed {t}")

SCOPE_TYPES = ["client", "role", "team"]
SCOPE_VALUES = ["alice", "bob", "admin", "ops"]
EFFECTS = ["allow", "deny", "allow", "deny", "bogus"]
ROLES = ["admin", "ops", "-"]
CLIENTS = ["alice", "bob", "carol", "-"]

for _ in range(60):
    ops.append("clear")
    for _ in range(rng.randint(0, 6)):
        ops.append("grant {} {} {} {} {}".format(
            rng.choice(SCOPE_TYPES), rng.choice(SCOPE_VALUES), rng.choice(tools),
            rng.choice(EFFECTS), rng.randint(-2, 3)))  # small range -> frequent priority ties
    for _ in range(25):
        ops.append("dyn {} {} {}".format(rng.choice(tools + ["nonexistent_tool"]), rng.choice(ROLES), rng.choice(CLIENTS)))

out = os.path.join(HERE, "corpus", "mcp_policy.txt")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as f:
    f.write("\n".join(ops) + "\n")
print(f"wrote {out}: {len(ops)} ops")

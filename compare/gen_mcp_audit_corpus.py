#!/usr/bin/env python3
"""Generates the mcp_audit parity corpus to stdout (deterministic, seed 20261230).

CI writes it to build/corpus_mcp_audit.txt, so it is not committed. Keys are unique per line.
Values never hold `=` or TAB. Latency stays below 1e15 ms (see mcp_audit.blood).
"""
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

TOOLS = ["github_read", "fs.write", "slack post", "x\\\"y", "back\\slash", "মিশ্র টুল"]
LAT = ["0", "1", "5", "10", "12", "123", "1230", "1200", "999999", "-5", "-150", "42", "100000000"]
TENANTS = ["acme", " t2 ", "default", "", "t 3", "ওয়ান", "t\"q"]
AGENTS = ["unknown", "a1", "", "bot \"x\""]
ROLES = ["agent", "", "admin"]
PROVIDERS = ["openai", "", "unknown"]
HASHES = ["", "abc123", "h\\\"q"]
STATUSES = ["ok", "error", "", "partial"]
ERRORS = ["", "boom \"x\"", "timeout"]
SERVERS = ["", "srv-a", "supremeai-mcp"]
OPTIONAL = ["latency", "error", "tenant", "agent", "role", "provider", "hash", "status", "ref",
            "hitl", "approver", "server"]
POOL = {
    "latency": LAT, "error": ERRORS, "tenant": TENANTS, "agent": AGENTS, "role": ROLES,
    "provider": PROVIDERS, "hash": HASHES, "status": STATUSES, "ref": ["ref-1", "", "r \"2\""],
    "hitl": ["0", "1"], "approver": ["", "boss", "ক"], "server": SERVERS,
}
n_id = 0


def line(op: str) -> str:
    global n_id
    n_id += 1
    parts = [op]
    if rng.random() < 0.98:
        parts.append(f"tool={rng.choice(TOOLS)}")
    parts.append(f"decision={rng.choice(['ALLOW', 'DENY', 'HITL'])}")
    parts.append(f"risk={rng.choice(['R0', 'R3', 'R6'])}")
    parts.append(f"id=id-{n_id}")
    parts.append("ts=2026-12-30T10:00:00+00:00")
    for key in OPTIONAL:
        # tenant is almost always present, so most lines build a valid entry
        if rng.random() < (0.95 if key == "tenant" else 0.5):
            parts.append(f"{key}={rng.choice(POOL[key])}")
    return "\t".join(parts)


for _ in range(320):
    ops.append(line("build"))
for _ in range(330):
    ops.append(line("log"))
    if rng.random() < 0.01:
        ops.append("flush")

# A block of valid log lines with no explicit flush: the buffer reaches the threshold (50) twice.
for i in range(130):
    ops.append(f"log\ttool=v{i % 7}\tdecision=ALLOW\trisk=R0\tid=v-{i}\tts=2026-12-30T10:00:00+00:00"
               f"\ttenant=acme\tlatency={i * 37 - 500}")

# Hand-picked cases.
ops += [
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i1\tts=x\ttenant=acme\tlatency=12\tserver=",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i2\tts=x\ttenant=acme\tlatency=-5",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i3\tts=x\ttenant=acme\tlatency=1230\tstatus=",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i4\tts=x\ttenant=acme\tstatus=\terror=bad",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i5\tts=x\ttenant=default",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i6\tts=x",
    "build\tdecision=ALLOW\trisk=R0\tid=i7\tts=x\ttenant=acme",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i8\tts=x\ttenant=acme\thitl=1\tapprover=",
    "build\ttool=t\tdecision=ALLOW\trisk=R0\tid=i9\tts=x\ttenant=acme\tlatency=7\tserver=srv",
    "flush",
]

for op in ops:
    print(op)

#!/usr/bin/env python3
"""Generates the mcp_client parity corpus to stdout (deterministic, seed 20261230).

Committed as compare/corpus/mcp_client.txt.
"""
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

URLS = ["http://h:3771", "http://h:3771/", "http://h:3771//", "https://a.b/mcp", "https://a.b/mcp/",
        "https://a.b/sse", "https://a.b/sse/", "https://a.b/x/mcp", "http://h/MCP", "", "/",
        "http://h/mcp/sse", "http://h/sse/mcp", "ws://h/a/"]
DOMAINS = ["research_analysis", "code_generation", "other"]
NAMES = ["t1", "t2", "web_search", "code_generator", "t3", "gen"]


def server() -> str:
    if rng.random() < 0.2:
        return "fail"
    fields = ["ok"]
    for _ in range(rng.randint(0, 3)):
        tags = rng.sample(DOMAINS, rng.randint(0, 2))
        fields.append(f"{rng.choice(NAMES)}={','.join(tags) if tags else '-'}")
    return ";".join(fields)


for u in URLS:
    ops.append(f"endpoints\t{u}")
for _ in range(400):
    if rng.random() < 0.3:
        ops.append("\t".join(["endpoints", rng.choice(URLS) + rng.choice(["", "/", "/mcp", "/sse"])]))
    else:
        ops.append("\t".join(["discover", rng.choice(DOMAINS)] + [server() for _ in range(rng.randint(0, 3))]))
ops += [
    "discover\tresearch_analysis",
    "discover\tcode_generation",
    "discover\tcode_generation\tfail",
    "discover\tcode_generation\tok;gen=code_generation",
    "discover\tresearch_analysis\tok;web_search=other\tok;x=research_analysis,other",
    "bogus",
]
for op in ops:
    print(op)

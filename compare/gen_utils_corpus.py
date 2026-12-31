#!/usr/bin/env python3
"""Generates compare/corpus/utils.txt: operations for the utils ports (api_key_resolver, client_ip).

Deterministic (fixed seed). Values use ASCII only and avoid TAB, comma, "|" and "-" so the Python strip() and
Blood trim() agree and the TAB/comma/pipe formats stay unambiguous.
"""
import random
import sys

SEED = 20261230
N = 1200
rng = random.Random(SEED)

BASES = ["GEMINI_API_KEY", "GROQ_API_KEY", "SUPREMEAI_API_KEY", "GITHUB_MODELS_API_KEY"]
ALIAS_POOL = ["GROQ_API_KEYS", "GOOGLE_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"]
NAME_POOL = BASES + ["GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_12", "GEMINI_API_KEY_13",
                     "GROQ_API_KEY_3", "SUPREMEAI_API_KEY_1", "SUPREMEAI_LLM_ENDPOINT", "SUPREMEAI_CORE_URL",
                     "GOOGLE_API_KEY", "GROQ_API_KEYS", "GROQ_API_KEYS_1"]
VALUE_POOL = ["k1", "k2", "k3", "  k4  ", "", "   ", "dup", "dup", "k5", "key-with-dash", "abc123",
              "https://core.example.com/", "https://llm.example.com/v1", "http://x.test", "/", "x"]
MAXN_POOL = [-1, 0, 1, 2, 3, 12, 13, 14]
IP_PEERS = ["10.0.0.1", "192.168.1.9", "-", "::1"]
IP_XFF = ["1.2.3.4", "1.2.3.4, 5.6.7.8", "a, b, c, d", " 9.9.9.9 ", "", "-", "x,,y", "  ,  ", "p, q"]
TRUSTED_POOL = [0, 1, 2, 3, 4]


def pick(pool):
    return pool[rng.randrange(len(pool))]


def op_line():
    r = rng.random()
    if r < 0.25:
        name = pick(NAME_POOL)
        return f"set\t{name}\t{pick(VALUE_POOL)}"
    if r < 0.32:
        return f"unset\t{pick(NAME_POOL)}"
    if r < 0.45:
        return f"iter\t{pick(BASES + ALIAS_POOL)}\t{pick(MAXN_POOL)}"
    if r < 0.55:
        return f"resolve\t{pick(BASES + ALIAS_POOL)}\t{pick(MAXN_POOL)}"
    if r < 0.67:
        k = rng.randrange(0, 3)
        aliases = ",".join(pick(ALIAS_POOL) for _ in range(k)) if k else "-"
        return f"iter_alias\t{pick(BASES)}\t{aliases}\t{pick(MAXN_POOL)}"
    if r < 0.77:
        k = rng.randrange(0, 3)
        aliases = ",".join(pick(ALIAS_POOL) for _ in range(k)) if k else "-"
        return f"resolve_alias\t{pick(BASES)}\t{aliases}\t{pick(MAXN_POOL)}"
    if r < 0.87:
        return f"route\t{pick(MAXN_POOL)}"
    return f"ip\t{pick(IP_PEERS)}\t{pick(IP_XFF)}\t{pick(TRUSTED_POOL)}"


def main():
    # Fixed prefix: a route check for every environment shape, then random ops.
    ops = [
        "route\t12",
        "set\tSUPREMEAI_API_KEY\tt1",
        "route\t12",
        "set\tSUPREMEAI_CORE_URL\thttps://core.example.com/",
        "route\t12",
        "set\tSUPREMEAI_LLM_ENDPOINT\thttps://llm.example.com/v1",
        "route\t12",
        "unset\tSUPREMEAI_LLM_ENDPOINT",
        "unset\tSUPREMEAI_CORE_URL",
        "unset\tSUPREMEAI_API_KEY",
        "ip\t10.0.0.1\t1.2.3.4, 5.6.7.8\t1",
        "ip\t10.0.0.1\t1.2.3.4, 5.6.7.8\t0",
        "ip\t10.0.0.1\t1.2.3.4\t2",
        "ip\t-\t1.2.3.4, 5.6.7.8\t1",
        "ip\t10.0.0.1\t-\t1",
    ]
    ops += [op_line() for _ in range(N)]
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generates compare/corpus/platform_learner.txt: operations for the platform_learner port (pure part of
`learn_from_docs`).

Deterministic (fixed seed). The LLM text is `json.dumps` of a random dict; the port receives PARSE_OK and the fields
derived from that same dict (absent key = "~", list = comma-separated, "-" = empty). Invalid text gets PARSE_OK=0.
Values contain no TAB, `|`, `,` (except as list separators), `;`, or newline. Bodies include a long ASCII text (clip)
and a long multi-byte text (clip by code point).
"""
import json
import random
import sys

SEED = 20261231
N = 320
rng = random.Random(SEED)

NAMES = ["Fly", "acme", "GitHub", "neon", "Zeta", "vercel", "x", "Cloudy"]
DOCS = ["https://docs.example.com", "https://a.test/docs", "https://docs.fly.test/api"]
BODIES = ["Docs text one.", "API: /v1/deploy", "", "short"]
# Long bodies (the 15000-code-point clip) are rare, to keep the committed corpus small.
LONG_BODIES = ["a" * 15999, "b" * 16000, "c" * 15000 + "tail-after-cut"]
CATEGORIES = ["git", "hosting", "cloud", "database"]
DISPLAYS = ["Fly.io", "Acme Cloud", "Neon DB", "Zeta", "Cloudy"]
AUTH = ["oauth2", "pat", "api_key", "service_account"]
CAPS = ["hosting_deploy", "auth", "postgres", "repo_create", "edge", "web_services"]
DEPLOY = ["git_push", "api_upload", "cli_deploy", "container_push"]
SDKS = ["class A: pass", "class Client: pass", "x = 1"]


def pick(pool):
    return pool[rng.randrange(len(pool))]


def list_field(values):
    return "-" if not values else ",".join(values)


def learn_line():
    name = pick(NAMES)
    docs = pick(DOCS)
    r = rng.random()
    if r < 0.12:
        kind, arg = "status", str(pick([404, 500, 403, 429, 302]))
    elif r < 0.2:
        kind, arg = "error", "-"
    else:
        kind = "ok"
        arg = pick(BODIES) if rng.random() > 0.03 else pick(LONG_BODIES + ["é" * 16000])
    if rng.random() < 0.12:
        llm, parse_ok = "not json at all", "0"
        fields = ["~"] * 6
    else:
        d = {}
        if rng.random() < 0.85:
            d["display_name"] = pick(DISPLAYS)
        if rng.random() < 0.85:
            d["category"] = pick(CATEGORIES)
        if rng.random() < 0.85:
            d["auth_methods"] = rng.sample(AUTH, rng.randint(0, 3))
        if rng.random() < 0.85:
            d["capabilities"] = rng.sample(CAPS, rng.randint(0, 3))
        if rng.random() < 0.85:
            d["deploy_methods"] = rng.sample(DEPLOY, rng.randint(0, 2))
        if rng.random() < 0.85:
            d["sdk_code"] = pick(SDKS)
        if rng.random() < 0.5:
            d["api_endpoints"] = {"x": "/y"}
        llm = json.dumps(d)
        parse_ok = "1"
        fields = [
            d.get("display_name", "~") if "display_name" in d else "~",
            d["category"] if "category" in d else "~",
            list_field(d["auth_methods"]) if "auth_methods" in d else "~",
            list_field(d["capabilities"]) if "capabilities" in d else "~",
            list_field(d["deploy_methods"]) if "deploy_methods" in d else "~",
            d["sdk_code"] if "sdk_code" in d else "~",
        ]
    cols = [name, docs, kind, arg, llm, parse_ok] + fields
    return "learn\t" + "\t".join(cols)


def esc(text):
    """Corpus escaping (same as the harness `escape`): backslash doubled, newline as backslash-n."""
    return text.replace("\\", "\\\\").replace("\n", "\\n")


FENCE_CASES = [
    "", "   ", "plain text", "```", "```\n```", "```json\n{\"a\": 1}\n```", "```\n\n```",
    "  ```x\nab\n```b\n  ", "```json\n{\"display_name\": \"Z\"}", "{\"x\": 1}\n",
    "\n\n", "```\nline1\n\nline3\n```\n", "text\n```\nnot a fence end", "```py\nprint(1)\n```  \n\n",
    "  \n```\n", "```\n```\n```",
]


def fence_line():
    if rng.random() < 0.6:
        raw = pick(FENCE_CASES)
    else:
        parts = [pick(["```", "```json", "", "json", "{}", "x y", "   "]) for _ in range(rng.randint(1, 4))]
        raw = "\n".join(parts) + pick(["", "\n", "\n\n", " "])
    return "fence\t" + esc(raw)


def main():
    ops = ["clock\t0", "new", learn_line(), "list"] + [fence_line() for _ in range(40)]
    sec = 0
    for _ in range(N):
        r = rng.random()
        if r < 0.05:
            sec += rng.choice([1, 60, 86400, 951782400])
            ops.append(f"clock\t{sec}")
        elif r < 0.07:
            ops.append("new")
        elif r < 0.85:
            ops.append(learn_line())
        elif r < 0.93:
            ops.append(fence_line())
        else:
            ops.append("list")
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

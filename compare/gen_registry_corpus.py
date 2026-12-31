#!/usr/bin/env python3
"""Generates compare/corpus/registry.txt: operations for the registry port (PlatformRegistry, preloaded platforms).

Deterministic (fixed seed). Names mix case so the lowercase key is exercised (`GitHub` replaces `github` in place).
Values never contain TAB, `|`, `,` or `;`; list fields use "-" for empty.
"""
import random
import sys

SEED = 20261231
N = 700
rng = random.Random(SEED)

NAMES = ["github", "GitHub", "gitlab", "GITLAB", "vercel", "Vercel", "fly", "Fly", "aws", "gcp", "Render", "supabase",
         "cloudflare", "netlify", "neon", "Railway"]
DISPLAYS = ["Fly.io", "Cloudflare", "Neon", "Custom Host", "Alt Git"]
CATS = ["git", "hosting", "cloud", "database"]
STATUSES = ["active", "beta", "deprecated"]
AUTHS = ["oauth2", "pat", "api_key", "service_account", "-"]
CAPS = ["hosting_deploy,auth", "web_services", "postgres", "repo_create", "-", "edge"]
DEPLOY = ["git_push", "api_upload", "cli_deploy", "-"]
DOCS = ["https://example.com/docs", "https://docs.test", "https://fly.io/docs"]
SDKS = ["class A: pass", "class Client: pass", "-x"]


def pick(pool):
    return pool[rng.randrange(len(pool))]


def main():
    ops = ["clock\t0", "new", "get\tgithub", "list"]
    sec = 0
    for _ in range(N):
        r = rng.random()
        if r < 0.05:
            sec += rng.choice([1, 60, 86400, 951782400])
            ops.append(f"clock\t{sec}")
        elif r < 0.07:
            ops.append("new")
        elif r < 0.45:
            ops.append("\t".join([
                "reg", pick(NAMES), pick(DISPLAYS), pick(CATS), pick(STATUSES), pick(AUTHS), pick(CAPS), pick(DEPLOY),
                pick(DOCS), pick(SDKS),
            ]))
        elif r < 0.9:
            ops.append(f"get\t{pick(NAMES + ['missing', 'Missing'])}")
        else:
            ops.append("list")
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

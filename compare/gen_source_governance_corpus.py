#!/usr/bin/env python3
"""Generates compare/corpus/source_governance.txt: operations for the source_governance port.

Deterministic (fixed seed). Rules that keep the comparison well-defined:
- The clock strictly increases before every write (discover, add_policy, record, prune), so the
  ORDER BY keys (last_seen_at, created_at, retrieved_at) are unique.
- Float fields are thousandths (0..1000). Clock jumps of days are sometimes inserted so that prune deletes rows.
- URLs use only the forms the port parses: scheme://host[:port]/path and bare host/path (no netloc).
- Ids: source ids are computed like upstream (src- + sha256(url)[:16]); policy and learned ids are unique,
  with an occasional repeat to exercise the conflict path.
"""
import hashlib
import random
import sys

SEED = 20270101
N = 640
rng = random.Random(SEED)

URLS = [
    "https://www.Example.com/a", "https://example.com/b", "http://Docs.Python.org/3/", "https://docs.python.org/4/",
    "https://api.github.com/x", "https://blog.test.io/post?id=1", "example.org/plain", "https://sub.example.com:8443/p",
    "https://www.test.io/", "https://Example.com/c#frag",
]
STATES = ["UNKNOWN", "DISCOVERED", "APPROVAL_PENDING", "ALLOWLISTED", "BLOCKED", "DEFERRED"]
CATS = ["AI_DOCS", "OSS_REPO", "TECH_DOCS", "RESEARCH", "STANDARDS", "PUBLIC_API", "TECH_BLOG",
        "MODEL_PROVIDER_DOCS", "APPROVED_SITE", "APPROVED_DATASET", "UNKNOWN"]
DOMAINS = ["example.com", "docs.python.org", "api.github.com", "test.io", "sub.example.com:8443", "example.org"]
PROVIDERS = ["openai", "github"]
SCOPES = ["domain", "domain", "category", "provider"]
SUMMARIES = ["alpha", "beta", "gamma", "delta"]
TITLES = ["t1", "t2", "~"]
CAPS = ["-", "-", "ai", "ai,ops", "ops"]


def sid(url):
    return "src-" + hashlib.sha256(url.encode()).hexdigest()[:16]


def main():
    ops = ["clock\t0", "new"]
    now = 0
    pol_n = 0
    learn_n = 0
    pol_ids = []
    learn_ids = []

    def tick(lo=1, hi=30):
        nonlocal now
        now += rng.randint(lo, hi)
        ops.append(f"clock\t{now}")

    for _ in range(N):
        r = rng.random()
        if r < 0.10:
            tick()
            url = rng.choice(URLS)
            cat = rng.choice(CATS + ["~"])
            ops.append(f"discover\t{url}\t{cat}")
        elif r < 0.16:
            tick()
            pol_n += 1
            pid = f"pol-{pol_n:04d}"
            if pol_ids and rng.random() < 0.03:
                pid = rng.choice(pol_ids)  # conflict path
            else:
                pol_ids.append(pid)
            scope = rng.choice(SCOPES)
            if scope == "domain":
                sv = rng.choice(DOMAINS)
            elif scope == "category":
                sv = rng.choice(CATS)
            else:
                sv = rng.choice(PROVIDERS)
            decision = rng.choice(["ALLOWLISTED", "ALLOWLISTED", "BLOCKED", "APPROVAL_PENDING", "DEFERRED"])
            reason = rng.choice(["~", "trusted", "risky"])
            rate = rng.choice([0, 0, 5, 30, 120])
            budget = rng.choice([0, 0, 100, 500])
            req = rng.choice([0, 1])
            by = rng.choice(["alice", "bob"])
            ops.append(f"add_policy\t{pid}\tp{pol_n}\t{scope}\t{sv}\t{decision}\t{reason}\t{rate}\t{budget}\t{req}\t{by}")
        elif r < 0.30:
            tick(1, 40)
            learn_n += 1
            lid = f"learn-{learn_n:04d}"
            if learn_ids and rng.random() < 0.02:
                lid = rng.choice(learn_ids)
            else:
                learn_ids.append(lid)
            url = rng.choice(URLS)
            src = rng.choice([sid(url), "~"])
            typ = rng.choice(CATS)
            title = rng.choice(TITLES)
            summary = rng.choice(SUMMARIES + ["~"])
            chash = rng.choice(["~", "~", "~", "h1", "h2"])
            conf = rng.choice([0, 250, 500, 850, 1000])
            rel = rng.choice([0, 50, 100, 900])
            fresh = rng.choice([0, 500, 1000])
            caps = rng.choice(CAPS)
            ops.append(f"record\t{lid}\t{url}\t{src}\t{typ}\t{title}\t{summary}\t{chash}\t{conf}\t{rel}\t{fresh}\t{caps}")
        elif r < 0.38:
            ops.append(f"transition\t{sid(rng.choice(URLS))}\t{rng.choice(STATES)}")
        elif r < 0.44:
            ops.append(f"sources\t{rng.choice(['~'] + STATES)}\t{rng.choice(['~', '~'] + CATS)}\t{rng.choice([0, 1, 3, 20, -1])}")
        elif r < 0.48:
            ops.append(f"source\t{sid(rng.choice(URLS))}" if rng.random() < 0.9 else "source\tsrc-0000000000000000")
        elif r < 0.54:
            ops.append(f"allowed\t{rng.choice(URLS)}")
        elif r < 0.60:
            ops.append(f"policies\t{rng.choice([0, 1, 5, 50, -1])}")
        elif r < 0.66:
            dom = rng.choice(DOMAINS + ["~"])
            cat = rng.choice(CATS + ["~", "~"])
            prov = rng.choice(PROVIDERS + ["~"])
            ops.append(f"match\t{dom}\t{cat}\t{prov}")
        elif r < 0.69:
            tick(1, 10)
            ops.append(f"delete_policy\t{rng.choice(pol_ids) if pol_ids else 'pol-9999'}")
        elif r < 0.75:
            ops.append(f"learned\t{rng.choice([0, 250, 500, 850])}\t{rng.choice([0, 50, 100, 900])}\t"
                       f"{rng.choice(['~', '~'] + CATS)}\t{rng.choice([0, 3, 50, -1])}")
        elif r < 0.77:
            ops.append(f"delete_learned\t{rng.choice(learn_ids) if learn_ids else 'learn-9999'}")
        elif r < 0.85:
            if rng.random() < 0.3:
                now += rng.randint(86400, 3 * 86400)  # jump so that prune has old rows
                ops.append(f"clock\t{now}")
            ops.append(f"prune\t{rng.choice([1, 2, 7])}\t{rng.choice([0, 100, 500, 1000])}")
        elif r < 0.87:
            ops.append("new")
            pol_ids, learn_ids = [], []
        else:
            tick(1, 5)
            ops.append(f"discover\t{rng.choice(URLS)}\t~")
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generates compare/corpus/model_registry.txt (deterministic, seed 20261230).

Each block: reset, a few random overrides (valid and invalid), then queries for every
provider x category, chains, listings, and env checks. Empty fallback items (`a,,b`) are
left out on purpose: the two sides render them identically, but it is not a useful case.
"""
import os
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

PROVIDERS = ["openai", "anthropic", "google", "groq", "mistral", "nope"]
CATS = ["default", "fast", "coding", "vision", "fallback", "bogus"]
MODELS = ["gpt-4o", "gpt-4.1", "claude-3-opus", "gemini-2.5-flash", "llama-3.3-70b", "mixtral-8x7b-2"]
ENV_KEYS = ["OPENAI_MODEL", "GROQ_MODEL"]

for _ in range(70):
    ops.append("reset")
    for _ in range(rng.randint(0, 3)):
        prov = rng.choice(PROVIDERS[:5] if rng.random() < 0.85 else PROVIDERS)
        cat = rng.choice(CATS[:5] if rng.random() < 0.85 else CATS)
        if cat == "fallback":
            n = rng.randint(0, 3)
            val = "-" if n == 0 else ",".join(rng.sample(MODELS, n))
        else:
            val = "-" if rng.random() < 0.08 else rng.choice(MODELS)
        ops.append(f"override {prov} {cat} {val}")
    ops.append("build")
    for prov in PROVIDERS:
        ops.append(f"chain {prov}")
        for cat in CATS:
            ops.append(f"resolve {prov} {cat}")
    ops.append("list -")
    ops.append(f"list {rng.choice(PROVIDERS)}")
    key = rng.choice(ENV_KEYS)
    ops.append(f"env {key} {rng.choice(['-', 'env-model-x', 'env-model-y'])}")
    ops.append(f"envres {key} openai default")
    ops.append(f"envres {key} groq fallback")

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus", "model_registry.txt")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")
print(f"wrote {out}: {len(ops)} ops")

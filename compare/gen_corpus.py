#!/usr/bin/env python3
"""Generate the deterministic operation script shared by the Python and Blood circuit breakers.

Usage: python3 compare/gen_corpus.py > compare/corpus/circuit_breaker.txt

The output depends only on the seed and the constants below, so it can be regenerated and diffed.
"""
import random
import sys

SEED = 20261230
OPS_PER_CONFIG = 1500
PROVIDERS = ["openai", "anthropic", "gemini", "web", "relay"]
# (failure_threshold, cooldown_s, half_open_max). Includes cooldown 0 and half_open_max 0 edges.
CONFIGS = [(5, 30, 1), (1, 10, 1), (3, 0, 2), (2, 30, 0), (4, 60, 3)]


def generate() -> list[str]:
    rng = random.Random(SEED)
    lines: list[str] = []
    now = 0
    for threshold, cooldown, half_open_max in CONFIGS:
        lines.append(f"cfg {threshold} {cooldown} {half_open_max}")
        for _ in range(OPS_PER_CONFIG):
            # Non-decreasing integer clock. Steps around the cooldown values hit the boundary exactly.
            now += rng.choice([0, 0, 1, 1, 2, 5, 9, 10, 15, 29, 30, 31])
            provider = rng.choice(PROVIDERS)
            r = rng.random()
            if r < 0.35:
                lines.append(f"allow {now} {provider}")
            elif r < 0.55:
                lines.append(f"ok {now} {provider}")
            elif r < 0.80:
                lines.append(f"fail {now} {provider}")
            elif r < 0.88:
                lines.append(f"state {now} {provider}")
            elif r < 0.94:
                target = provider if rng.random() < 0.8 else "*"
                lines.append(f"reset {now} {target}")
            else:
                lines.append(f"snap {now}")
    return lines


if __name__ == "__main__":
    sys.stdout.write("\n".join(generate()) + "\n")

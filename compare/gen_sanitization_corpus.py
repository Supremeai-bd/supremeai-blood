#!/usr/bin/env python3
"""Generate the sanitization operation script shared by the Python and Blood ports.

Usage: python3 compare/gen_sanitization_corpus.py > compare/corpus/sanitization.txt

Deterministic: same seed, same output. Inputs are ASCII only and never end in a space, because
Unicode `\\b`/`\\s` and trailing-space handling are documented differences, not parity targets.
"""
import random
import string
import sys

SEED = 20261230
N_RANDOM = 2500

ALNUM = string.ascii_letters + string.digits
UPPER_DIGIT = string.ascii_uppercase + string.digits
HEX = "0123456789abcdef"


def rnd(rng: random.Random, n: int, alphabet: str = ALNUM) -> str:
    return "".join(rng.choice(alphabet) for _ in range(n))


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace(" ", "\\s")


def secret_snippets(rng: random.Random) -> list[str]:
    """Strings that should be redacted, one per upstream rule plus variants."""
    return [
        f"https://user:{rnd(rng, 12)}@api.example.com/v1",
        f"Authorization: Bearer {rnd(rng, 24)}",
        f"header basic {rnd(rng, 16)}",
        f"api_key={rnd(rng, 20)}",
        f'"api-key": "{rnd(rng, 18)}"',
        f"secret: {rnd(rng, 14)}",
        f"token = {rnd(rng, 22)}",
        f"password='{rnd(rng, 10)}'",
        f"passwd:{rnd(rng, 9)}",
        f"pwd={rnd(rng, 11)}",
        f"credential\"  :  {rnd(rng, 13)}",
        f"sk-{rnd(rng, 24)}",
        f"pk_live_{rnd(rng, 20)}",
        f"ghp_{rnd(rng, 36)}",
        f"gho_{rnd(rng, 40)}",
        f"github_pat_{rnd(rng, 30)}",
        f"xoxb-{rnd(rng, 14)}-{rnd(rng, 10)}",
        "AKIA" + rnd(rng, 16, UPPER_DIGIT),
        "AIza" + rnd(rng, 35),
        f"eyJhbGci{rnd(rng, 10)}.{rnd(rng, 12)}.{rnd(rng, 8)}",
        "-----BEGIN RSA PRIVATE KEY-----\n" + rnd(rng, 40) + "\n-----END RSA PRIVATE KEY-----",
    ]


def near_miss(rng: random.Random) -> list[str]:
    """Strings that should NOT be redacted: short values, wrong prefixes, embedded words."""
    return [
        "monkey business",
        "tokens are cheap",
        "sk-short",
        f"skunk-{rnd(rng, 20)}",
        "password=short",
        "hello world",
        f"ghx_{rnd(rng, 36)}",
        "AKIA123",
        "the ratio is 3.14159265358979",
        "plain sentence with no secrets at all",
        f"path /usr/share/{rnd(rng, 10, string.ascii_lowercase)}",
    ]


def mask_pairs(rng: random.Random) -> list[tuple[str, str]]:
    keys = ["api_key", "password", "monkey", "max_tokens", "Authorization", "name", "keyboard",
            "X-Token", "secret_name", "description", "token", "Secret", "passwd", "credential"]
    values = [
        rnd(rng, 20),
        "hello",
        "short",
        f"sk-{rnd(rng, 20)}",
        "9f86d081884c7d659a2feaa0c55ad015",
        "9F86D081884C7D659A2FEAA0C55AD015",
        "Xy7" * 14,
        "abcdefghijklmnopqrstuvwxyz",
        "$2b$12$" + rnd(rng, 22),
        "ab cd ef gh ij",
        "",
    ]
    return [(k, v) for k in keys for v in values]


def looks_values(rng: random.Random) -> list[str]:
    return [
        rnd(rng, 30),
        rnd(rng, 40, ALNUM + "+/=_-"),
        "9f86d081884c7d659a2feaa0c55ad015",
        "9F86D081884C7D659A2FEAA0C55AD015",
        "a" * 11,
        "a" * 12,
        "b" * 32,
        "ab" * 40,
        "AKIA" + rnd(rng, 16, UPPER_DIGIT),
        "xoxa-" + rnd(rng, 12),
        f"github_pat_{rnd(rng, 25)}",
        f"ghs_{rnd(rng, 36)}",
        f"pk-{rnd(rng, 18)}",
        "$argon2id$v=19$m=65536",
        "$2a$10$" + rnd(rng, 20),
        "https://a:b@host.example",
        "eyAAAAAA.BBBBBBBBBBBB.",
        "hello world, this is text",
        "password123!",
    ]


def generate() -> list[str]:
    rng = random.Random(SEED)
    lines: list[str] = []
    for s in secret_snippets(rng) + near_miss(rng):
        lines.append(f"redact {esc(s)}")
    # Mixed lines: a secret embedded in ordinary text, several secrets in one line.
    snippets = secret_snippets(rng) + near_miss(rng)
    for _ in range(N_RANDOM):
        k = rng.choice([1, 1, 2, 3])
        parts = [rng.choice(snippets) for _ in range(k)]
        filler = rnd(rng, rng.randint(0, 12), string.ascii_lowercase)
        text = (filler + " " if filler else "") + " and ".join(parts)
        if text.endswith(" "):
            text = text.rstrip(" ") + "x"
        lines.append(f"redact {esc(text)}")
        lines.append(f"diag {esc(text)}")
    for v in looks_values(rng):
        lines.append(f"looks {esc(v)}")
    for k, v in mask_pairs(rng):
        lines.append(f"mask {esc(k)}\t{esc(v)}")
    return lines


if __name__ == "__main__":
    sys.stdout.write("\n".join(generate()) + "\n")

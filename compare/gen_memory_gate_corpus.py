#!/usr/bin/env python3
"""Generates compare/corpus/memory_gate.txt (deterministic, seed 20261230).

Exercises threshold clamping, unigram tokenization, TF-IDF cosine scores, multi-entry gating,
cross-domain leak checks, and upstream quirks UB-030..UB-033.
"""
import random

SEED = 20261230
rng = random.Random(SEED)


def esc(s: str) -> str:
    return (
        s.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("|", "\\p")
    )


def fmt_entry(eid: str, domain: str, content: str) -> str:
    return f"{esc(eid)}|{esc(domain)}|{esc(content)}"


VOCAB_OPS = [
    "gateway", "router", "circuit", "breaker", "cooldown", "provider", "timeout",
    "retry", "latency", "quota", "pool", "health", "probe", "failover", "token",
]
VOCAB_BILLING = [
    "invoice", "ledger", "payment", "refund", "tax", "currency", "stripe",
    "subscription", "receipt", "billing", "credit", "balance", "charge",
]
VOCAB_ML = [
    "cosine", "tfidf", "embedding", "vector", "threshold", "memory", "domain",
    "context", "query", "document", "ranking", "recall", "precision",
]
VOCAB_SHARED = ["alpha", "beta", "gamma", "delta", "epsilon", "user_1", "v2_0", "check"]
DOMAINS = ["ops", "billing", "ml", "auth", "support", ""]


def rand_doc(vocab: list[str], min_w: int = 1, max_w: int = 12) -> str:
    k = rng.randint(min_w, max_w)
    words = [rng.choice(vocab) for _ in range(k)]
    # Mix casing and separators to exercise _unigrams.
    seps = [" ", "  ", ", ", "-", ":", "\n", "\t", " | ", " / "]
    pieces: list[str] = []
    for idx, w in enumerate(words):
        if rng.random() < 0.15:
            w = w.upper()
        elif rng.random() < 0.15:
            w = w.capitalize()
        pieces.append(w)
        if idx + 1 < len(words):
            pieces.append(rng.choice(seps))
    return "".join(pieces)


ops: list[str] = []

# 1. Threshold configuration & clamping edge cases.
for thr in [
    "default", "0.0", "-0.0", "0.25", "0.5", "0.72", "0.85", "0.99", "1.0",
    "-0.5", "-100.0", "1.5", "99.9", "nan", "-nan", "inf", "-inf", "not_a_float", "default",
]:
    ops.append(f"cfg\t{thr}")

# 2. Unigram tokenization edge cases.
UNIGRAM_CASES = [
    "",
    "   \t\n  ",
    "!!!---...",
    "hello",
    "Hello_World 123! foo-bar",
    "A_B_C 007 x9_y8",
    "café naïve résumé",
    "বাংলা প্রশ্ন উত্তর",
    "日本語 テスト 123_abc",
    "emoji 🚀🔥 test_42!",
    "pipe|char\\slash\nnewline\ttab",
    "___",
    "0 1 2 999999999",
    "MixedCase_With123Numbers---And...Punctuation??",
]
for text in UNIGRAM_CASES:
    ops.append(f"unigrams\t{esc(text)}")

# 3. Direct pair similarity cases (exact matches, disjoint, TF repeats, UB-030 cases).
for n_terms in range(1, 13):
    s = " ".join(f"w{i}" for i in range(n_terms))
    ops.append(f"sim\t{esc(s)}\t{esc(s)}")

SIM_FIXED = [
    ("", ""),
    ("hello", ""),
    ("", "hello"),
    ("বাংলা", "বাংলা"),
    ("alpha beta", "gamma delta"),
    ("alpha beta gamma", "alpha beta delta"),
    ("alpha alpha beta", "alpha beta beta"),
    ("gateway router circuit", "gateway router circuit breaker"),
    ("token", "token token token"),
    ("a b c d e", "a b c x y"),
    ("a a a b", "a b b b"),
]
for q, c in SIM_FIXED:
    ops.append(f"sim\t{esc(q)}\t{esc(c)}")

ALL_VOCAB = VOCAB_OPS + VOCAB_BILLING + VOCAB_ML + VOCAB_SHARED
for _ in range(300):
    pool = rng.choice([VOCAB_OPS, VOCAB_BILLING, VOCAB_ML, VOCAB_SHARED, ALL_VOCAB])
    q = rand_doc(pool, 1, 10)
    if rng.random() < 0.5:
        c = rand_doc(pool, 1, 12)
    else:
        c = rand_doc(ALL_VOCAB, 0, 12)
    ops.append(f"sim\t{esc(q)}\t{esc(c)}")

# 4. Deterministic edge cases & upstream quirks (UB-030..UB-033).
ops.append("cfg\tdefault")
# Empty entry list.
ops.append("gate\tgateway router")
ops.append("gate\t")
# Empty / punctuation / non-ASCII queries.
e_sample = [
    fmt_entry("e1", "ops", "gateway circuit breaker"),
    fmt_entry("e2", "bn", "বাংলা প্রশ্ন"),
]
ops.append("gate\t\t" + "\t".join(e_sample))
ops.append("gate\t!!! ---\t" + "\t".join(e_sample))
ops.append("gate\tবাংলা প্রশ্ন\t" + "\t".join(e_sample))

# UB-030: threshold=1.0 exact matches (1..10 terms).
ops.append("cfg\t1.0")
for n_terms in range(1, 11):
    s = " ".join(f"w{i}" for i in range(n_terms))
    ops.append(f"gate\t{esc(s)}\t{fmt_entry('exact', 'd', s)}")
    ops.append(f"leak\t{esc(s)}\t{fmt_entry('exact', 'd', s)}")

# UB-031: batch-dependent IDF flips target from rejected alone to retained in batch.
ops.append("cfg\t0.72")
target_entry = fmt_entry("target", "d", "alpha beta delta")
ops.append(f"leak\talpha beta gamma\t{target_entry}")
distractors = [fmt_entry(f"x{i}", "other", "delta") for i in range(50)]
ops.append("gate\talpha beta gamma\t" + "\t".join([target_entry] + distractors))
# Reverse direction: adding distractors containing shared terms drops shared IDF!
shared_distractors = [fmt_entry(f"s{i}", "other", "alpha beta") for i in range(30)]
t2 = fmt_entry("t2", "d", "alpha beta alpha beta delta")
ops.append(f"leak\talpha beta alpha beta gamma\t{t2}")
ops.append("gate\talpha beta alpha beta gamma\t" + "\t".join([t2] + shared_distractors))

# UB-032: domain field ignored.
ops.append(f"leak\tgateway routing policy\t{fmt_entry('f1', 'finance', 'gateway routing policy')}")
ops.append(
    "gate\tgateway routing policy\t"
    + fmt_entry("a1", "finance", "gateway routing policy")
    + "\t"
    + fmt_entry("a2", "ops", "gateway routing policy")
)

# UB-033: threshold=0.0 retains empty/disjoint entries for non-empty query, rejects for empty query.
ops.append("cfg\t0.0")
ops.append(f"gate\thello\t{fmt_entry('empty', 'd', '')}\t{fmt_entry('disj', 'd', 'world')}")
ops.append(f"gate\t\t{fmt_entry('empty', 'd', '')}\t{fmt_entry('hello', 'd', 'hello')}")
ops.append(f"leak\thello\t{fmt_entry('empty', 'd', '')}")
ops.append(f"leak\t\t{fmt_entry('hello', 'd', 'hello')}")

# 5. Randomized stateful workload across thresholds, batch sizes, and domains.
THRESHOLDS = ["0.0", "0.2", "0.4", "0.5", "0.72", "0.85", "0.95", "1.0", "default"]
for step in range(900):
    r = rng.random()
    if r < 0.06:
        ops.append(f"cfg\t{rng.choice(THRESHOLDS)}")
    elif r < 0.14:
        # Random unigram line
        s = rand_doc(ALL_VOCAB, 0, 8)
        ops.append(f"unigrams\t{esc(s)}")
    elif r < 0.35:
        pool = rng.choice([VOCAB_OPS, VOCAB_BILLING, VOCAB_ML, VOCAB_SHARED])
        q = rand_doc(pool, 0, 8)
        c_pool = pool if rng.random() < 0.65 else ALL_VOCAB
        c = q if rng.random() < 0.15 else rand_doc(c_pool, 0, 10)
        entry = fmt_entry(f"l{step}", rng.choice(DOMAINS), c)
        ops.append(f"leak\t{esc(q)}\t{entry}")
    else:
        pool = rng.choice([VOCAB_OPS, VOCAB_BILLING, VOCAB_ML, VOCAB_SHARED])
        q = rand_doc(pool, 0, 8)
        n_entries = rng.randint(0, 10)
        ents: list[str] = []
        for j in range(n_entries):
            mode = rng.random()
            if mode < 0.12:
                c = q
            elif mode < 0.20:
                c = ""
            elif mode < 0.60:
                c = rand_doc(pool, 1, 10)
            else:
                c = rand_doc(ALL_VOCAB, 1, 10)
            ents.append(fmt_entry(f"e{step}_{j}", rng.choice(DOMAINS), c))
        if ents:
            ops.append(f"gate\t{esc(q)}\t" + "\t".join(ents))
        else:
            ops.append(f"gate\t{esc(q)}")

with open("compare/corpus/memory_gate.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(ops) + "\n")

print(len(ops))

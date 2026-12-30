#!/usr/bin/env python3
"""Generates the intent_parser parity corpus to stdout (deterministic, seed 20261230).

Committed as compare/corpus/intent_parser.txt. Tasks are ASCII plus Bangla text, no TAB, no quotes, no backslash.
"""
import random

SEED = 20261230
rng = random.Random(SEED)
ops: list[str] = []

WORDS = ["fix", "build", "the", "login", "page", "improve", "random", "domain", "train", "constrain",
         "flora", "click", "dom", "prove", "hi", "ok", "Explain", "WHY", "kore", "problem", "x", "a",
         "improve-it", "gpu", "screenshot", "deep", "reasoning", "bypass", "auth", "delete", "production",
         "করো", "বানাও", "লগইন", "পেজ", "বিশ্লেষণ", "কিভাবে", "কী", "ব", "আমি", "kivabe", "korbo",
         "?", "!", "-", "rm", "-rf", "/", "formal", "logic", "UI", "test", "more", "context"]
ROLES = ["user", "assistant", "system"]
MARKERS = ["Could you provide more context on this?", "নির্দিষ্ট করে বলুন কী চান", "Please clarify",
           "Here is the answer.", "সম্পূর্ণ বিবরণ দিন", "need more detail", ""]


def task() -> str:
    r = rng.random()
    if r < 0.05:
        return ""
    n = rng.randint(1, 5)
    t = " ".join(rng.choice(WORDS) for _ in range(n))
    if rng.random() < 0.2:
        t = " " + t + "  "
    return t


for _ in range(900):
    if rng.random() < 0.35:
        for _ in range(rng.randint(1, 3)):
            ops.append("\t".join(["msg", rng.choice(ROLES), rng.choice(MARKERS)]))
    ops.append("\t".join(["parse", task()]))

for _ in range(60):
    keys = rng.sample(["theme", "default_model", "lang", "x", "tz"], rng.randint(0, 4))
    ops.append("\t".join(["ctx"] + [f"{k}={rng.choice(['dark', 'light', 'gpt', 'বাংলা', ''])}" for k in keys]))

# Hand-picked: keyword collisions (UB-017 candidates), Bangla length, markers, destructive words.
ops += [
    "parse\timprove the login page",
    "parse\tprove that this is right",
    "parse\trandom thing",
    "parse\tconstrain the output",
    "parse\tflora",
    "parse\tbuild it",
    "parse\tকরো",
    "parse\tলগইন ঠিক",
    "parse\tওহ হো",
    "parse\tওহ হো ব",
    "parse\tab",
    "parse\t  hi  ",
    "parse\tdrop database now",
    "parse\tdelete production please",
    "parse\tdisable security",
    "parse\tgpu job",
    "parse\tfine-tune the model",
    "parse\tscreenshot the page",
    "parse\tclick here",
    "msg\tassistant\tCould you specify which file?",
    "parse\tok",
    "parse\tok",
    "msg\tassistant\tসম্পূর্ণ বিবরণ দিন",
    "parse\tyes",
    "msg\tuser\tcould you provide more context",
    "parse\tyes",
    "msg\tassistant\tAll good",
    "parse\tyes",
    "ctx",
    "ctx\ttheme=dark\tdefault_model=gpt",
    "ctx\tdefault_model=claude\tlang=bn\ttheme=বাংলা",
    "bogus",
]

for op in ops:
    print(op)

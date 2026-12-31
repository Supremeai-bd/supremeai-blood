#!/usr/bin/env python3
"""Generates compare/corpus/capability_node.txt: operations for the capability_node and governed_executor ports.

Deterministic (fixed seed). Capability ids are unique within a run (`c1`, `c2`, ...) except for a few deliberate reuses: a duplicate id makes
the registry insert fail (both sides return `err`), and the handler stored before the insert stays (UB-090). Values avoid TAB, `|`, `;`, `/` and `,` inside text fields.
"""
import random
import sys

SEED = 20261231
N = 900
rng = random.Random(SEED)

SIGS = [f"sig.{c}" for c in "abcdefgh"]
TENANTS = ["t1", "t2", "-"]
TEXTS = ["out-1", "out 2", "boom", "bad input", "42"]
CTX_TENANTS = ["t1", "t2"]


def pick(pool):
    return pool[rng.randrange(len(pool))]


def ctx_cap(sig):
    # Mostly the matching capability; sometimes a mismatch or an unknown one.
    return sig if rng.random() < 0.85 else pick(SIGS + ["sig.x"])


def main():
    ops = [
        "dispatch\tsig.a\tsig.a\tt1",
        "reg\tc0\tsig.a\tt1\tok\tfirst",
        "reg\tc0x\tsig.a\tt1\tok\tdup-handler",
        "creg\tc0c\tsig.b\t-",
        "creg\tc0d\tsig.b\tt1",
        "dispatch\tsig.b\tsig.b\tt1",
        "exec\tsig.b\tsig.b\tt1",
        "exec\tsig.a\tsig.a\tt2",
        "dispatch\tsig.a\tsig.b\tt1",
    ]
    counter = 1
    used = ["c0", "c0c", "c0d"]
    for _ in range(N):
        r = rng.random()
        if r < 0.22:
            cid = f"c{counter}" if rng.random() >= 0.03 else pick(used)
            if cid.startswith("c") and cid[1:].isdigit() and int(cid[1:]) == counter:
                counter += 1
            used.append(cid)
            ops.append(f"reg\t{cid}\t{pick(SIGS)}\t{pick(TENANTS)}\t{pick(['ok', 'raise'])}\t{pick(TEXTS)}")
        elif r < 0.30:
            cid = f"c{counter}" if rng.random() >= 0.03 else pick(used)
            if cid.startswith("c") and cid[1:].isdigit() and int(cid[1:]) == counter:
                counter += 1
            used.append(cid)
            ops.append(f"creg\t{cid}\t{pick(SIGS)}\t{pick(TENANTS)}")
        elif r < 0.70:
            sig = pick(SIGS)
            ops.append(f"dispatch\t{sig}\t{ctx_cap(sig)}\t{pick(CTX_TENANTS)}")
        else:
            sig = pick(SIGS)
            ops.append(f"exec\t{sig}\t{ctx_cap(sig)}\t{pick(CTX_TENANTS)}")
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

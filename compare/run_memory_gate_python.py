#!/usr/bin/env python3
"""Reference side of the memory_gate parity harness (upstream memory_gate.py, unchanged).

Script lines: see memory_gate_harness.blood.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from gateway_pkg import memory_gate as mg  # noqa: E402  (upstream, unchanged)


def unescape(s: str) -> str:
    out: list[str] = []
    n = len(s)
    i = 0
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            e = s[i + 1]
            if e == "n":
                out.append("\n")
            elif e == "t":
                out.append("\t")
            elif e == "p":
                out.append("|")
            elif e == "\\":
                out.append("\\")
            else:
                out.append(e)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def parse_entry(raw: str) -> mg.MemoryEntry:
    p = raw.split("|")
    entry_id = unescape(p[0]) if len(p) > 0 else ""
    domain = unescape(p[1]) if len(p) > 1 else ""
    content = unescape(p[2]) if len(p) > 2 else ""
    return mg.MemoryEntry(entry_id=entry_id, domain=domain, content=content)


def join_ids(entries: list[mg.MemoryEntry]) -> str:
    return ",".join(e.entry_id for e in entries) if entries else "-"


def pair_similarity(query: str, content: str) -> float:
    q_tokens = mg._unigrams(query)
    if not q_tokens:
        return 0.0
    c_tokens = mg._unigrams(content)
    docs = [q_tokens, c_tokens]
    idf = mg._idf(docs)
    return mg._cosine(mg._tfidf(q_tokens, idf), mg._tfidf(c_tokens, idf))


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    gate = mg.MemoryGate()
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        if op == "cfg":
            if f[1] == "default":
                gate = mg.MemoryGate()
                out.append(f"thr={gate.threshold:.6f}")
            else:
                try:
                    v = float(f[1])
                    gate = mg.MemoryGate(v)
                    out.append(f"thr={gate.threshold:.6f}")
                except ValueError:
                    out.append("err")
        elif op == "unigrams":
            toks = mg._unigrams(unescape(f[1]))
            out.append(",".join(toks) if toks else "-")
        elif op == "sim":
            s = pair_similarity(unescape(f[1]), unescape(f[2]))
            out.append(f"{s:.6f}")
        elif op == "gate":
            query = unescape(f[1])
            entries = [parse_entry(raw) for raw in f[2:]]
            res = gate.gate(query, entries)
            ret = join_ids(res.retained)
            rej = join_ids(res.rejected)
            out.append(
                f"ret={ret} rej={rej} lc={res.leak_count} lr={res.leak_rate:.6f} thr={res.threshold:.6f}"
            )
        elif op == "leak":
            entry = parse_entry(f[2])
            out.append("true" if gate.is_cross_domain_leak(unescape(f[1]), entry) else "false")
        else:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

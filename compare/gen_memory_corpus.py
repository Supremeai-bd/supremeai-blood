"""Generate deterministic parity corpus for memory (apps/gateway/memory.py)."""

from __future__ import annotations

import json
import pathlib
import random

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "memory.txt"


def j(obj: object) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def main() -> None:
    rng = random.Random(20260406)
    lines: list[str] = []

    # 1. score cases (20 curated + 40 randomized)
    score_pairs = [
        ("", ""),
        ("", "hello"),
        ("hello", ""),
        ("!!!", "???"),
        ("Hello, World!", "world hello"),
        ("alpha beta gamma", "alpha beta delta"),
        ("foo_bar 123", "FOO_BAR 123 456"),
        ("a a a b", "a b b"),
        ("one-two-three", "one two three four"),
        ("x_1 y_2", "x_1"),
        ("CamelCase_99", "camelcase_99"),
        ("a", "b"),
        ("a b c d e", "a b c d e f"),
        ("dup dup dup", "dup"),
        ("0 1 2 3", "2 3 4 5"),
        ("line1\nline2\tline3", "line2 line3 line4"),
        ("punct...word!!!", "word"),
        ("___", "___ _"),
        ("token", "TOKEN_2 token"),
        ("alpha beta gamma delta epsilon", "alpha gamma epsilon zeta eta"),
    ]
    for q, t in score_pairs:
        lines.append(f"score\t{j(q)}\t{j(t)}")

    vocab = [
        "alpha", "beta", "gamma", "delta", "epsilon", "router", "gateway",
        "memory", "cache", "qdrant", "vector", "token_1", "model_v2", "user",
        "session", "retry", "circuit", "policy", "config", "budget",
    ]
    for _ in range(40):
        q = " ".join(rng.choices(vocab, k=rng.randint(0, 6)))
        t = " ".join(rng.choices(vocab, k=rng.randint(0, 8)))
        lines.append(f"score\t{j(q)}\t{j(t)}")

    # 2. Curated stateful MemoryStore scenarios (upsert, tie-breaking, top_k, UB-050)
    lines.append("reset")
    lines.append(f"count\t{j(None)}")
    lines.append(f"store\t{j('ns1')}\t{j('a')}\tmem-f1\t100.25\t{j('alpha beta')}\t{j({'k': 1})}")
    lines.append(f"store\t{j('ns1')}\t{j('b')}\tmem-f2\t101.50\t{j('alpha beta')}\t{j({})}")
    lines.append(f"store\t{j('ns2')}\t{j('a')}\tmem-f3\t102.75\t{j('alpha gamma')}\t{j({})}")
    # Upsert id='a' in ns1 moves it after 'b'
    lines.append(f"store\t{j('ns1')}\t{j('a')}\tmem-f4\t103.00\t{j('alpha beta')}\t{j({})}")
    # Empty item_id falls back to fresh_id
    lines.append(f"store\t{j('ns1')}\t{j('')}\tmem-fresh-1\t104.00\t{j('gamma delta')}\t{j({})}")
    lines.append(f"store\t{j('')}\t{j(None)}\tmem-fresh-2\t105.00\t{j('alpha empty_ns')}\t{j({})}")
    lines.append(f"count\t{j(None)}")
    lines.append(f"count\t{j('ns1')}")
    lines.append(f"count\t{j('ns2')}")
    lines.append(f"count\t{j('')}")  # UB-050: counts ALL
    lines.append(f"search\t{j('alpha beta')}\t5\t{j('ns1')}\t0.0")
    lines.append(f"search\t{j('alpha beta')}\t1\t{j('ns1')}\t0.0")
    lines.append(f"search\t{j('alpha beta')}\t0\t{j('ns1')}\t0.0")
    lines.append(f"search\t{j('alpha beta')}\t-1\t{j('ns1')}\t0.0")
    lines.append(f"search\t{j('alpha beta')}\t-10\t{j('ns1')}\t0.0")
    lines.append(f"search\t{j('alpha beta')}\t5\t{j('ns1')}\t0.5")
    lines.append(f"search\t{j('alpha beta')}\t5\t{j('ns1')}\t1.0")
    lines.append(f"search\t{j('alpha beta')}\t5\t{j('')}\t0.0")     # UB-050: searches ALL
    lines.append(f"search\t{j('alpha beta')}\t5\t{j(None)}\t0.0")
    lines.append(f"clear\t{j('ns2')}")
    lines.append(f"count\t{j(None)}")
    lines.append(f"clear\t{j('')}")  # UB-050: clears ALL namespaces
    lines.append(f"count\t{j(None)}")

    # Randomized stateful MemoryStore operations (250 ops across 5 sessions)
    namespaces = ["default", "tenant_a", "tenant_b", "ops", ""]
    ids_pool = ["id-1", "id-2", "id-3", "id-4", "id-5", "", None]
    fresh_seq = 0
    for _sess in range(5):
        lines.append("reset")
        for _step in range(50):
            r = rng.random()
            if r < 0.45:
                fresh_seq += 1
                ns = rng.choice(namespaces)
                iid = rng.choice(ids_pool)
                txt = " ".join(rng.choices(vocab, k=rng.randint(1, 6)))
                created = round(1700000000.0 + fresh_seq * 1.25, 2)
                lines.append(f"store\t{j(ns)}\t{j(iid)}\tmem-rnd{fresh_seq:04d}\t{created}\t{j(txt)}\t{j({})}")
            elif r < 0.80:
                q = " ".join(rng.choices(vocab, k=rng.randint(0, 4)))
                top_k = rng.choice([-2, -1, 0, 1, 3, 5, 10])
                ns = rng.choice(namespaces + [None])
                thr = rng.choice([0.0, 0.1, 0.25, 0.5, 0.75, 1.0])
                lines.append(f"search\t{j(q)}\t{top_k}\t{j(ns)}\t{thr}")
            elif r < 0.92:
                ns = rng.choice(namespaces + [None])
                lines.append(f"count\t{j(ns)}")
            else:
                ns = rng.choice(namespaces + [None])
                lines.append(f"clear\t{j(ns)}")

    # 3. q_url and q_headers (15 cases)
    for u in [
        "http://localhost:6333",
        "http://localhost:6333/",
        "http://localhost:6333///",
        "https://qdrant.example.com/api/",
        "/",
        "",
    ]:
        lines.append(f"q_url\t{j(u)}")
    for ak in [None, "", "my-secret-key", "k123", "token with spaces"]:
        lines.append(f"q_headers\t{j(ak)}")

    # 4. q_pid (30 cases covering UUID, mem- stripping UB-052, uppercase, trailing \n, UUIDv5)
    pid_cases = [
        "mem-12345678-1234-1234-1234-1234567890ab",
        "MEM-12345678-1234-1234-1234-1234567890ab",
        "12345678-1234-1234-1234-1234567890AB",
        "mem-ABCDEF01-2345-6789-abcd-ef0123456789",
        "12345678-mem-1234-1234-1234-1234567890ab",
        "mem-mem-12345678-1234-1234-1234-1234567890ab",
        "12345678-1234-1234-1234-1234567890ab\n",
        "12345678-1234-1234-1234-1234567890ab\n\n",
        "12345678-1234-1234-1234-1234567890ag",
        "12345678-1234-1234-1234-1234567890a",
        "12345678-1234-1234-1234-1234567890abc",
        "mem-abc123def456",
        "shared-id",
        "",
        "mem-",
        "mem-mem-",
        "tenant-a:doc-1",
        "00000000-0000-0000-0000-000000000000",
        "ffffffff-ffff-ffff-ffff-ffffffffffff",
        "mem-00000000-0000-0000-0000-000000000000",
    ]
    for iid in pid_cases:
        lines.append(f"q_pid\t{j(iid)}")
    for k in range(10):
        lines.append(f"q_pid\t{j(f'mem-item-{k}-rnd-{rng.randint(1000, 9999)}')}")

    # 5. q_embed (60 cases across vector sizes 0, 1, 4, 8, 16, 32, 128)
    embed_cases = [
        (0, "hello world"),
        (1, "hello world"),
        (4, ""),
        (4, "!!! ???"),
        (4, "hello"),
        (8, "hello world hello"),
        (16, "alpha beta gamma delta"),
        (16, "Alpha BETA gamma_1 123"),
        (32, "supremeai gateway memory qdrant vector search"),
        (128, "deterministic md5 bag of words embedding test"),
    ]
    for vs, txt in embed_cases:
        lines.append(f"q_embed\t{vs}\t{j(txt)}")
    for _ in range(50):
        vs = rng.choice([1, 4, 8, 16, 32])
        txt = " ".join(rng.choices(vocab, k=rng.randint(0, 10)))
        lines.append(f"q_embed\t{vs}\t{j(txt)}")

    # 6. q_parse (25 cases)
    qparse_cases: list[str] = [
        j({"result": []}),
        j({}),
        j({"result": [{"id": "p1", "score": 0.912345, "payload": {"id": "m1", "text": "hello", "namespace": "ns1", "metadata": {"a": 1}, "created": 123.45}}]}),
        j({"result": [{"id": 999, "score": 0.5, "payload": {"text": "fallback id"}}]}),
        j({"result": [{"id": "p2", "score": "0.123456", "payload": {}}]}),
        j({"result": [{"id": "p3"}]}),
        j({"result": [
            {"id": "1", "score": 0.99995, "payload": {"id": "m1", "text": "first", "namespace": "a", "created": 10}},
            {"id": "2", "score": 0.00005, "payload": {"id": "m2", "text": "second\nline", "namespace": "b", "created": 20.5}},
            {"id": "3", "score": -0.25, "payload": {"id": "m3", "text": "neg score", "namespace": "", "created": 0}},
        ]}),
        "{not json",
        "[]",
        "null",
        j({"result": "bad"}),
        j({"result": [123]}),
    ]
    for raw_resp in qparse_cases:
        lines.append(f"q_parse\t{raw_resp}")
    for k in range(13):
        hits = []
        for h_i in range(rng.randint(0, 4)):
            hit: dict = {"id": f"pt-{k}-{h_i}", "score": round(rng.uniform(-0.2, 1.0), 6)}
            payload: dict = {}
            if rng.random() < 0.8:
                payload["id"] = f"mem-{k}-{h_i}"
            if rng.random() < 0.8:
                payload["text"] = " ".join(rng.choices(vocab, k=rng.randint(1, 4)))
            if rng.random() < 0.7:
                payload["namespace"] = rng.choice(["default", "ns1", "ns2"])
            if rng.random() < 0.7:
                payload["created"] = round(rng.uniform(0, 10000), 2)
            hit["payload"] = payload
            hits.append(hit)
        lines.append(f"q_parse\t{j({'result': hits})}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} lines to {OUT}")


if __name__ == "__main__":
    main()

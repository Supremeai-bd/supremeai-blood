"""Run a memory parity script against vendored apps/gateway/memory.py."""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys
import uuid
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference" / "python"))

from gateway_pkg import memory as mem


def fmt_f64(v: float, places: int) -> str:
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    clean = 0.0 if v == 0.0 else v
    return f"{clean:.{places}f}"


def join_or_dash(xs: list[str], sep: str) -> str:
    return "-" if not xs else sep.join(xs)


def fmt_hits(hits: list[dict], with_created: bool) -> str:
    parts = []
    for h in hits:
        sc = fmt_f64(float(h["score"]), 4)
        txt = json.dumps(str(h["text"]), ensure_ascii=True)
        if with_created:
            cr = fmt_f64(float(h["created"]), 2)
            parts.append(f"{h['id']}|{sc}|{h['namespace']}|{txt}|{cr}")
        else:
            parts.append(f"{h['id']}|{sc}|{h['namespace']}|{txt}")
    return join_or_dash(parts, ";")


def qdrant_point_id_py(item_id: str) -> str:
    # Exact logic from QdrantMemoryStore.store lines 173-179
    point_id = item_id.replace("mem-", "")
    if not re.match(
        r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
        point_id,
        re.IGNORECASE,
    ):
        point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, item_id))
    return point_id


def qdrant_parse_py(json_text: str) -> list[dict] | None:
    # Exercise QdrantMemoryStore.search's JSON parsing path via a mocked HTTP response.
    qs = mem.QdrantMemoryStore("http://127.0.0.1:6333")
    raw_bytes = json_text.encode("utf-8")

    class FakeResp:
        def read(self) -> bytes:
            return raw_bytes

        def __enter__(self) -> FakeResp:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

    try:
        data = json.loads(json_text)
        if not isinstance(data, dict):
            return None
        res_raw = data.get("result", [])
        if not isinstance(res_raw, list) or any(not isinstance(h, dict) for h in res_raw):
            return None
    except ValueError:
        return None

    with mock.patch("urllib.request.urlopen", return_value=FakeResp()):
        return qs.search(query="q")


def main() -> int:
    store = mem.MemoryStore()
    out: list[str] = []
    for raw in sys.stdin.read().splitlines():
        if not raw or raw.startswith("#"):
            continue
        f = raw.split("\t")
        op = f[0]
        if op == "reset":
            store = mem.MemoryStore()
            out.append("ok")
        elif op == "score":
            q = json.loads(f[1])
            t = json.loads(f[2])
            out.append(fmt_f64(store._score(q, t), 6))
        elif op == "store":
            ns = json.loads(f[1])
            iid = json.loads(f[2])
            fresh = f[3]
            created = float(f[4])
            text = json.loads(f[5])
            meta = json.loads(f[6])
            effective_id = iid if iid else fresh
            item = store.store(
                text=text,
                namespace=ns,
                item_id=effective_id,
                metadata=meta if isinstance(meta, dict) else None,
            )
            item.created = created
            out.append(f"id={item.id}\tns={item.namespace}\tcreated={fmt_f64(item.created, 2)}")
        elif op == "search":
            q = json.loads(f[1])
            top_k = int(f[2])
            ns = json.loads(f[3])
            thr = float(f[4])
            hits = store.search(query=q, top_k=top_k, namespace=ns, threshold=thr)
            out.append(fmt_hits(hits, False))
        elif op == "clear":
            ns = json.loads(f[1])
            out.append(str(store.clear(namespace=ns)))
        elif op == "count":
            ns = json.loads(f[1])
            out.append(str(store.count(namespace=ns)))
        elif op == "q_url":
            u = json.loads(f[1])
            qs = mem.QdrantMemoryStore(u)
            out.append(qs.qdrant_url)
        elif op == "q_headers":
            ak = json.loads(f[1])
            qs = mem.QdrantMemoryStore("http://x", api_key=ak)
            hs = [f"{k}={v}" for k, v in qs._headers().items()]
            out.append(join_or_dash(hs, ","))
        elif op == "q_pid":
            iid = json.loads(f[1])
            out.append(json.dumps(qdrant_point_id_py(iid), ensure_ascii=True))
        elif op == "q_embed":
            vsize = int(f[1])
            txt = json.loads(f[2])
            if vsize == 0:
                out.append("-")
            else:
                qs = mem.QdrantMemoryStore("http://x", vector_size=vsize)
                vec = qs._embed(txt)
                out.append(join_or_dash([fmt_f64(v, 6) for v in vec], ","))
        elif op == "q_parse":
            res = qdrant_parse_py(f[1])
            if res is None:
                out.append("err")
            else:
                out.append(fmt_hits(res, True))
        else:
            out.append(f"unknown {op}")
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run a memory_store parity script against vendored apps/gateway/service/memory_store.py (real SQLite)."""

from __future__ import annotations

import json
import logging
import math
import pathlib
import sqlite3
import sys
import tempfile
from unittest import mock

logging.disable(logging.CRITICAL)

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference" / "python"))

import gateway_pkg
import gateway_pkg.service

sys.modules["gateway"] = gateway_pkg
sys.modules["gateway.service"] = gateway_pkg.service

from gateway_pkg.service import memory_store as ms


def fmt_f64(v: float, places: int) -> str:
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    clean = 0.0 if v == 0.0 else v
    return f"{clean:.{places}f}"


def jstr(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def join_or_dash(xs: list[str], sep: str) -> str:
    return "-" if not xs else sep.join(xs)


def fmt_msgs(msgs: list[dict]) -> str:
    parts = []
    for m in msgs:
        cj = jstr(str(m["content"]))
        cr = fmt_f64(float(m["created_at"]), 2)
        parts.append(
            f"{m['id']}|{m['sequence_no']}|{m['role']}|{cj}|{m['provider']}|{m['model']}|{cr}"
        )
    return join_or_dash(parts, ";")


def fake_uuid(raw_id: str, prefix: str) -> object:
    tail = raw_id[len(prefix):] if raw_id.startswith(prefix) else raw_id
    return type("_FakeUUID", (), {"hex": tail})()


def main() -> int:
    td = tempfile.TemporaryDirectory()
    db_idx = 0

    def new_store() -> ms.CanonicalMemoryStore:
        nonlocal db_idx
        db_idx += 1
        db_path = str(pathlib.Path(td.name) / f"canonical_{db_idx}.db")
        return ms.CanonicalMemoryStore(db_path=db_path)

    store = new_store()
    out: list[str] = []

    try:
        for raw in sys.stdin.read().splitlines():
            if not raw or raw.startswith("#"):
                continue
            f = raw.split("\t")
            op = f[0]
            if op == "reset":
                store = new_store()
                out.append("ok")
            elif op == "save_conv":
                cid = json.loads(f[1])
                uid = json.loads(f[2])
                title = json.loads(f[3])
                summary = json.loads(f[4])
                lang = json.loads(f[5])
                style = json.loads(f[6])
                meta = json.loads(f[7])
                now = float(f[8])
                try:
                    with mock.patch.object(ms.time, "time", return_value=now):
                        rec = store.save_conversation(
                            conversation_id=cid,
                            user_id=uid,
                            title=title,
                            summary=summary,
                            language_pref=lang,
                            response_style=style,
                            metadata=meta,
                        )
                    out.append(f"ok|{rec['id']}|{fmt_f64(float(rec['updated_at']), 2)}")
                except PermissionError:
                    out.append("err:perm")
                except ValueError:
                    out.append("err:val")
            elif op == "get_conv":
                cid = json.loads(f[1])
                uid = json.loads(f[2])
                conv = store.get_conversation(cid, user_id=uid)
                if conv is None:
                    out.append("none")
                else:
                    tj = jstr(str(conv["title"]))
                    sj = jstr(str(conv["summary"]))
                    cr = fmt_f64(float(conv["created_at"]), 2)
                    up = fmt_f64(float(conv["updated_at"]), 2)
                    ms_str = fmt_msgs(conv["messages"])
                    out.append(
                        f"{conv['id']}|{conv['user_id']}|{tj}|{sj}|"
                        f"{conv['language_pref']}|{conv['response_style']}|{cr}|{up}|{ms_str}"
                    )
            elif op == "recent":
                cid = json.loads(f[1])
                lim = int(f[2])
                uid = json.loads(f[3])
                msgs = store.get_recent_history(cid, limit=lim, user_id=uid)
                out.append(fmt_msgs(msgs))
            elif op == "update_summary":
                cid = json.loads(f[1])
                summ = json.loads(f[2])
                uid = json.loads(f[3])
                now = float(f[4])
                with mock.patch.object(ms.time, "time", return_value=now):
                    store.update_conversation_summary(cid, summ, user_id=uid)
                out.append("ok")
            elif op == "append_msg":
                cid = json.loads(f[1])
                role = json.loads(f[2])
                content = json.loads(f[3])
                uid = json.loads(f[4])
                prov = json.loads(f[5])
                model = json.loads(f[6])
                seq = None if f[7] == "null" else int(f[7])
                meta = json.loads(f[8])
                title = json.loads(f[9])
                mid = f[10]
                cnow = float(f[11])
                mnow = float(f[12])
                try:
                    with (
                        mock.patch.object(ms.time, "time", side_effect=[cnow, mnow]),
                        mock.patch.object(ms.uuid, "uuid4", return_value=fake_uuid(mid, "msg-")),
                    ):
                        m = store.append_canonical_message(
                            conversation_id=cid,
                            role=role,
                            content=content,
                            user_id=uid,
                            provider=prov,
                            model=model,
                            sequence_no=seq,
                            metadata=meta,
                            title=title,
                        )
                    out.append(
                        f"ok|{m['id']}|{m['sequence_no']}|{m['role']}|{fmt_f64(float(m['created_at']), 2)}"
                    )
                except PermissionError:
                    out.append("err:perm")
                except ValueError:
                    out.append("err:val")
                except sqlite3.IntegrityError:
                    out.append("err:integrity")
            elif op == "set_consent":
                uid = json.loads(f[1])
                en = f[2] == "1"
                now = float(f[3])
                try:
                    with mock.patch.object(ms.time, "time", return_value=now):
                        r = store.set_personal_memory_consent(uid, en)
                    eb = "1" if r["enabled"] else "0"
                    out.append(f"ok|{eb}|{fmt_f64(float(r['updated_at']), 2)}")
                except ValueError:
                    out.append("err:val")
            elif op == "get_pstate":
                uid = json.loads(f[1])
                inc = f[2] == "1"
                try:
                    st = store.get_personal_memory_state(uid, include_disabled=inc)
                    eb = "1" if st["enabled"] else "0"
                    u = "-" if st["updated_at"] is None else fmt_f64(float(st["updated_at"]), 2)
                    parts = [
                        f"{m['memory_key']}={jstr(str(m['memory_value']))}@{fmt_f64(float(m['updated_at']), 2)}"
                        for m in st["memories"]
                    ]
                    out.append(f"ok|{eb}|{u}|{join_or_dash(parts, ';')}")
                except ValueError:
                    out.append("err:val")
            elif op == "ingest_personal":
                uid = json.loads(f[1])
                now = float(f[2])
                msgs = json.loads(f[3])
                with mock.patch.object(ms.time, "time", return_value=now):
                    applied = store.ingest_consented_personal_memory(uid, msgs)
                parts = [f"{a['op']}:{a['key']}" for a in applied]
                out.append(join_or_dash(parts, ";"))
            elif op == "clear_personal":
                uid = json.loads(f[1])
                mk = json.loads(f[2])
                try:
                    n = store.clear_personal_memory(uid, memory_key=mk)
                    out.append(f"ok|{n}")
                except ValueError:
                    out.append("err:val")
            elif op == "upsert_durable":
                uid = json.loads(f[1])
                mk = json.loads(f[2])
                mv = json.loads(f[3])
                conf = float(f[4])
                scid = json.loads(f[5])
                fid = f[6]
                now = float(f[7])
                with (
                    mock.patch.object(ms.time, "time", return_value=now),
                    mock.patch.object(ms.uuid, "uuid4", return_value=fake_uuid(fid, "mem-")),
                    mock.patch.object(ms, "sync_cloud_user_memory_upsert", return_value=False),
                ):
                    rec = store.upsert_user_memory(
                        user_id=uid,
                        memory_key=mk,
                        memory_value=mv,
                        confidence=conf,
                        source_conv_id=scid,
                    )
                if rec is None:
                    out.append("blocked")
                else:
                    out.append(
                        f"ok|{rec['id']}|{rec['memory_key']}|{jstr(str(rec['memory_value']))}|"
                        f"{fmt_f64(float(rec['updated_at']), 2)}"
                    )
            elif op == "del_durable":
                uid = json.loads(f[1])
                mk = json.loads(f[2])
                cr = f[3] == "1"
                with mock.patch.object(ms, "sync_cloud_user_memory_forget", return_value=cr):
                    ok = store.delete_user_memory(uid, mk)
                out.append("1" if ok else "0")
            elif op == "get_durable":
                uid = json.loads(f[1])
                cloud = json.loads(f[2])
                with mock.patch.object(ms, "fetch_cloud_user_memories", return_value=cloud):
                    rows = store.get_user_durable_memories(uid)
                parts = []
                for r in rows:
                    sc = "-" if r.get("source_conv_id") is None else str(r["source_conv_id"])
                    parts.append(
                        f"{r['id']}|{r['memory_key']}|{jstr(str(r['memory_value']))}|"
                        f"{fmt_f64(float(r['confidence']), 2)}|{sc}|{fmt_f64(float(r['updated_at']), 2)}"
                    )
                out.append(join_or_dash(parts, ";"))
            elif op == "ingest_turn":
                uid = json.loads(f[1])
                scid = json.loads(f[2])
                pfx = f[3]
                now = float(f[4])
                msgs = json.loads(f[5])
                seq_box = [0]

                def next_uuid() -> object:
                    seq_box[0] += 1
                    return fake_uuid(f"{pfx}-{seq_box[0]}", "mem-")

                with (
                    mock.patch.object(ms.time, "time", return_value=now),
                    mock.patch.object(ms.uuid, "uuid4", side_effect=next_uuid),
                    mock.patch.object(ms, "sync_cloud_user_memory_upsert", return_value=False),
                    mock.patch.object(ms, "sync_cloud_user_memory_forget", return_value=False),
                ):
                    applied = store.ingest_turn_user_memories(uid, msgs, source_conv_id=scid)
                parts = []
                for a in applied:
                    if "value" in a:
                        parts.append(f"{a['op']}:{a['key']}={jstr(str(a['value']))}")
                    else:
                        parts.append(f"{a['op']}:{a['key']}")
                out.append(join_or_dash(parts, ";"))
            elif op == "log_attempt":
                aid = f[1]
                req = f[2]
                cid = json.loads(f[3])
                prov = json.loads(f[4])
                sc = int(f[5])
                lat = int(f[6])
                mod = json.loads(f[7])
                err = json.loads(f[8])
                now = float(f[9])
                with (
                    mock.patch.object(ms.time, "time", return_value=now),
                    mock.patch.object(ms.uuid, "uuid4", return_value=fake_uuid(aid, "pa-")),
                ):
                    store.log_provider_attempt(
                        request_id=req,
                        conversation_id=cid,
                        provider=prov,
                        status_code=sc,
                        latency_ms=lat,
                        model=mod,
                        error_message=err,
                    )
                with store._conn() as conn:
                    cnt = conn.execute("SELECT COUNT(*) FROM provider_attempts").fetchone()[0]
                out.append(f"ok|{cnt}")
            else:
                out.append(f"unknown {op}")
    finally:
        td.cleanup()

    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

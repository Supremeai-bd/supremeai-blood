"""Run a user_memory_engine parity script against vendored apps/gateway/service/user_memory_engine.py."""

from __future__ import annotations

import json
import math
import pathlib
import sys
import uuid
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference" / "python"))

import gateway_pkg
import gateway_pkg.service

sys.modules["gateway"] = gateway_pkg
sys.modules["gateway.service"] = gateway_pkg.service

from gateway_pkg.service import user_memory_engine as ume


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


def cloud_parse_py(uid: str, now: float, rows_json: str) -> list[dict]:
    ume.clear_memory_engine_caches()
    try:
        rows = json.loads(rows_json)
    except ValueError:
        rows = None
    with (
        mock.patch.object(ume, "_supabase_creds", return_value=("https://example.supabase.co", "k")),
        mock.patch.object(ume, "_sb_rest", return_value=rows),
        mock.patch.object(ume.time, "time", return_value=now),
    ):
        return ume.fetch_cloud_user_memories(uid)


def briefing_py(query: str, limit: int, rows_json: str) -> list[str]:
    ume.clear_memory_engine_caches()
    try:
        rows = json.loads(rows_json)
    except ValueError:
        rows = None
    now = 1700000000.0
    if isinstance(rows, list):
        ume._COLLECTIVE_CACHE = (now, rows)
    else:
        ume._COLLECTIVE_CACHE = (now, [])
    with mock.patch.object(ume.time, "time", return_value=now):
        return ume.get_collective_ai_briefing(query_text=query, limit=limit)


def main() -> int:
    out: list[str] = []
    for raw in sys.stdin.read().splitlines():
        if not raw or raw.startswith("#"):
            continue
        f = raw.split("\t")
        op = f[0]
        if op == "safe":
            t = json.loads(f[1])
            out.append("1" if ume.is_safe_memory_text(t) else "0")
        elif op == "clean":
            s = json.loads(f[1])
            out.append(jstr(ume._clean_value(s)))
        elif op == "slug":
            note = json.loads(f[1])
            out.append(ume._slug_key_for_note(note))
        elif op == "uuid":
            s = json.loads(f[1])
            u = ume._as_valid_uuid(s)
            out.append(u if u is not None else "-")
        elif op == "fallback_id":
            uid = json.loads(f[1])
            mkey = json.loads(f[2])
            out.append(f"mem-{uuid.uuid5(uuid.NAMESPACE_OID, f'{uid}:{mkey}').hex[:12]}")
        elif op == "extract":
            msgs = json.loads(f[1])
            ops = ume.extract_durable_user_memories(msgs if isinstance(msgs, list) else [])
            parts = [
                f"{item.op}|{item.key}|{item.kind}|{fmt_f64(item.confidence, 2)}|{jstr(item.value)}|{jstr(item.source_quote)}"
                for item in ops
            ]
            out.append(join_or_dash(parts, ";"))
        elif op == "cloud_parse":
            uid = json.loads(f[1])
            now = float(f[2])
            items = cloud_parse_py(uid, now, f[3])
            parts = []
            for it in items:
                scid = "-" if it.get("source_conv_id") is None else str(it["source_conv_id"])
                parts.append(
                    f"{it['id']}|{it['memory_key']}|{jstr(str(it['memory_value']))}|"
                    f"{fmt_f64(float(it['confidence']), 2)}|{scid}|{fmt_f64(float(it['updated_at']), 2)}"
                )
            out.append(join_or_dash(parts, ";"))
        elif op == "briefing":
            q = json.loads(f[1])
            lim = int(f[2])
            lines = briefing_py(q, lim, f[3])
            out.append(join_or_dash([jstr(x) for x in lines], ";"))
        else:
            out.append(f"unknown {op}")
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

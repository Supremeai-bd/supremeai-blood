#!/usr/bin/env python3
"""Python reference runner for M47 `model_binding_store` parity."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD_PATH = ROOT / "reference" / "python" / "gateway_pkg" / "service" / "model_binding_store.py"


def _load_mod():
    spec = importlib.util.spec_from_file_location("mbs_ref", MOD_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mbs_ref"] = mod
    spec.loader.exec_module(mod)
    return mod


def _dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _norm_binding(b: dict, include_updated_by: bool) -> dict:
    out = {
        "binding_key": b["binding_key"],
        "scope": b["scope"],
        "provider": b["provider"],
        "key_label": b["key_label"],
        "models": b["models"],
        "default_model": b["default_model"],
        "vision_models": b["vision_models"],
        "rate_limit_per_min": b["rate_limit_per_min"],
        "enabled": b["enabled"],
        "priority": b["priority"],
        "note": b["note"],
    }
    if include_updated_by:
        out["updated_by"] = b["updated_by"]
    return out


def main() -> None:
    mbs = _load_mod()
    tmpdir = tempfile.TemporaryDirectory()
    db_file = Path(tmpdir.name) / "bindings.sqlite3"
    os.environ["SUPREMEAI_MODEL_BINDINGS_PATH"] = str(db_file)
    for k in ("SUPREMEAI_MODEL_BINDINGS_DSN", "SUPABASE_DATABASE_URL", "DATABASE_URL"):
        os.environ.pop(k, None)

    def _set_db_env(req: dict):
        os.environ["SUPREMEAI_MODEL_BINDINGS_PATH"] = req.get("path_env", "")
        os.environ["SUPREMEAI_MODEL_BINDINGS_DSN"] = req.get("dsn_env", "")
        os.environ["SUPABASE_DATABASE_URL"] = req.get("supabase_url", "")
        os.environ["DATABASE_URL"] = req.get("database_url", "")

    def _restore_sqlite_env():
        os.environ["SUPREMEAI_MODEL_BINDINGS_PATH"] = str(db_file)
        for k in ("SUPREMEAI_MODEL_BINDINGS_DSN", "SUPABASE_DATABASE_URL", "DATABASE_URL"):
            os.environ.pop(k, None)

    try:
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            req = json.loads(line)
            op = req["op"]

            if op == "postgres_dsn":
                _set_db_env(req)
                print(_dumps({"dsn": mbs._postgres_dsn()}))
                _restore_sqlite_env()
                continue

            if op == "db_path":
                os.environ["SUPREMEAI_MODEL_BINDINGS_PATH"] = req.get("path_env", "")
                print(_dumps({"path": str(mbs.db_path())}))
                _restore_sqlite_env()
                continue

            if op == "normalize_binding_key":
                try:
                    k = mbs.normalize_binding_key(req.get("scope", ""), req.get("label", ""))
                    print(_dumps({"ok": True, "key": k}))
                except ValueError as exc:
                    print(_dumps({"ok": False, "error": str(exc)}))
                continue

            if op == "validate_binding_payload":
                try:
                    b = mbs.validate_binding_payload(req.get("payload", {}))
                    print(_dumps({"ok": True, "binding": _norm_binding(b, False)}))
                except ValueError as exc:
                    print(_dumps({"ok": False, "error": str(exc)}))
                continue

            if op == "reset_store":
                if db_file.exists():
                    db_file.unlink()
                mbs._invalidate()
                mbs._set_error("")
                print(_dumps({"ok": True}))
                continue

            if op == "upsert_binding":
                try:
                    b = mbs.validate_binding_payload(req.get("payload", {}))
                    mbs.upsert_binding(b, actor=req.get("actor", "admin"))
                    print(_dumps({"ok": True, "binding_key": b["binding_key"]}))
                except ValueError as exc:
                    print(_dumps({"ok": False, "error": str(exc)}))
                continue

            if op == "delete_binding":
                deleted = mbs.delete_binding(req["binding_key"], actor=req.get("actor", "admin"))
                print(_dumps({"deleted": deleted}))
                continue

            if op == "get_binding":
                b = mbs.get_binding(req["binding_key"])
                print(_dumps(_norm_binding(b, True) if b is not None else None))
                continue

            if op == "list_bindings":
                rows = mbs.list_bindings(include_disabled=bool(req.get("include_disabled", True)))
                print(_dumps([_norm_binding(r, True) for r in rows]))
                continue

            if op == "recent_audit":
                rows = mbs.recent_audit(limit=int(req.get("limit", 50)))
                print(
                    _dumps(
                        [
                            {
                                "action": r["action"],
                                "binding_key": r["binding_key"],
                                "actor": r["actor"],
                                "has_payload": bool(r["payload"]),
                            }
                            for r in rows
                        ]
                    )
                )
                continue

            if op == "resolve_binding":
                b = mbs.resolve_binding(req.get("provider", ""), req.get("key_label", ""))
                print(_dumps(b["binding_key"] if b is not None else None))
                continue

            if op == "bound_models":
                res = mbs.bound_models(req.get("provider", ""), req.get("eligible"), req.get("key_label", ""))
                print(_dumps(list(res) if res is not None else None))
                continue

            if op == "bound_default_model":
                print(_dumps(mbs.bound_default_model(req.get("provider", ""), req.get("key_label", ""))))
                continue

            if op == "status_snapshot":
                # Keep warm cache loaded from real SQLite first so postgres DSN test doesn't try psycopg2!
                mbs._load_all()
                _set_db_env(req)
                mbs._set_error(req.get("last_error", ""))
                snap = mbs.status_snapshot()
                print(
                    _dumps(
                        {
                            "backend": snap["backend"],
                            "db_path": snap["db_path"],
                            "bindings": snap["bindings"],
                            "enabled": snap["enabled"],
                            "cache_ttl_s": f"{snap['cache_ttl_s']:.1f}",
                            "last_error": snap["last_error"],
                            "path_env": snap["path_env"],
                        }
                    )
                )
                _restore_sqlite_env()
                mbs._set_error("")
                continue

            print(_dumps({"error": f"unknown_op:{op}"}))
    finally:
        tmpdir.cleanup()


if __name__ == "__main__":
    main()

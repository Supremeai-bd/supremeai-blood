#!/usr/bin/env python3
"""Reference Python runner for M51 gateway_storage parity suite (real SQLite + fallback)."""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import sys
import tempfile
import types
from pathlib import Path

logging.disable(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_storage(clock_box, uuid_box):
    for pkg in ("gateway", "gateway.service"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    ss_stub = types.ModuleType("gateway.service.storage_security")
    ss_stub._assert_production_storage_path = lambda p: None
    ss_stub._is_production_storage_env = lambda: False
    sys.modules["gateway.service.storage_security"] = ss_stub

    ph_stub = types.ModuleType("gateway.service.password_hashing")
    ph_stub.hash_password = lambda pw: "hash-placeholder"
    ph_stub.verify_password = lambda pw, st: st == "hash-placeholder"
    ph_stub.needs_rehash = lambda st: False
    sys.modules["gateway.service.password_hashing"] = ph_stub

    spec = importlib.util.spec_from_file_location("gateway.service.storage", str(GW / "service" / "storage.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gateway.service.storage"] = mod
    spec.loader.exec_module(mod)

    class _FakeTime:
        @staticmethod
        def time():
            return clock_box[0]

    class _FakeUUID:
        @staticmethod
        def uuid4():
            val = uuid_box[0]
            return types.SimpleNamespace(hex=val)

    mod.time = _FakeTime
    mod.uuid = _FakeUUID
    return mod


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    clock = [1000.0]
    uuid_box = ["000000000001"]
    mod = _load_storage(clock, uuid_box)

    out = []
    with tempfile.TemporaryDirectory() as td:
        db_counter = 0

        def _reset(mem_fallback: bool):
            nonlocal db_counter
            db_counter += 1
            mod._INITIALIZED_PATHS.clear()
            for k in list(mod._MEM_FALLBACK.keys()):
                mod._MEM_FALLBACK[k] = {}
            mod._MEM_FALLBACK["passkeys"] = {}
            mod._USE_MEM_FALLBACK = mem_fallback
            mod._DB_PATH = os.path.join(td, f"gw_{db_counter}.db")

        _reset(False)

        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            req = json.loads(line)
            op = req["op"]
            if "now" in req:
                clock[0] = float(req["now"])
            if op == "new":
                _reset(bool(req.get("mem_fallback", False)))
                out.append(_dump({"ok": True}))
            elif op == "save_conv":
                try:
                    c = mod.save_conversation(
                        req["conv_id"],
                        user_id=req.get("user_id", ""),
                        title=req.get("title", None),
                        metadata=req.get("metadata", None),
                    )
                    out.append(_dump({
                        "id": c["id"], "ok": True, "title": c["title"],
                        "updated_at": int(c["updated_at"]), "user_id": c["user_id"],
                    }))
                except PermissionError as exc:
                    out.append(_dump({"error": "PermissionError", "message": str(exc), "ok": False}))
                except RuntimeError as exc:
                    out.append(_dump({"error": "RuntimeError", "message": str(exc), "ok": False}))
            elif op == "add_msg":
                try:
                    m = mod.add_message(
                        req["conv_id"],
                        req.get("role", "user"),
                        req.get("content", ""),
                        msg_id=req.get("msg_id", "m1"),
                        extra=req.get("extra", None),
                        user_id=req.get("user_id", ""),
                    )
                    out.append(_dump({
                        "conversation_id": m["conversation_id"], "id": m["id"],
                        "ok": True, "role": m["role"],
                    }))
                except PermissionError as exc:
                    out.append(_dump({"error": "PermissionError", "message": str(exc), "ok": False}))
                except RuntimeError as exc:
                    out.append(_dump({"error": "RuntimeError", "message": str(exc), "ok": False}))
            elif op == "get_conv":
                uid = req.get("user_id") or None
                c = mod.get_conversation(req["conv_id"], user_id=uid)
                if not c:
                    out.append(_dump({"found": False}))
                else:
                    out.append(_dump({
                        "found": True,
                        "id": c["id"],
                        "message_count": c["message_count"],
                        "messages": [
                            {"content": m["content"], "extra": m["extra"], "id": m["id"], "role": m["role"]}
                            for m in c["messages"]
                        ],
                        "metadata": c["metadata"],
                        "title": c["title"],
                        "user_id": c["user_id"],
                    }))
            elif op == "list_convs":
                uid = req.get("user_id") or None
                rows = mod.list_conversations(user_id=uid, limit=int(req.get("limit", 50)))
                out.append(_dump({
                    "items": [
                        {
                            "id": r["id"], "message_count": r["message_count"],
                            "title": r["title"], "updated_at": int(r["updated_at"]), "user_id": r["user_id"],
                        }
                        for r in rows
                    ]
                }))
            elif op == "del_conv":
                uid = req.get("user_id") or None
                out.append(_dump({"deleted": mod.delete_conversation(req["conv_id"], user_id=uid)}))
            elif op == "save_tb":
                mod.save_trusted_browser(
                    req["token_hash"],
                    req["email"],
                    float(req["expires_at"]),
                    user_agent=req.get("user_agent") or None,
                    browser_id=req.get("browser_id") or None,
                    uid=req.get("uid") or None,
                )
                out.append(_dump({"ok": True}))
            elif op == "get_tb":
                r = mod.get_valid_trusted_browser(req["token_hash"])
                if not r:
                    out.append(_dump({"found": False}))
                else:
                    out.append(_dump({
                        "browser_id": r["browser_id"], "email": r["email"],
                        "expires_at": int(r["expires_at"]), "found": True, "uid": r["uid"],
                    }))
            elif op == "del_tb":
                out.append(_dump({"ok": mod.delete_trusted_browser(req["token_hash"])}))
            elif op == "revoke_tb_hash":
                out.append(_dump({"ok": mod.revoke_trusted_browser_by_hash(req["token_hash"])}))
            elif op == "revoke_tb_id":
                out.append(_dump({"ok": mod.revoke_trusted_browser_by_id(req["uid"], req["browser_id"])}))
            elif op == "revoke_tb_all":
                out.append(_dump({"count": mod.revoke_all_trusted_browsers_for_user(req["uid"])}))
            elif op == "list_tb":
                rows = mod.list_trusted_browsers_for_user(req["uid"])
                out.append(_dump({"items": [{"created_at": int(r["created_at"]), "id": r["id"]} for r in rows]}))
            elif op == "purge_tb":
                out.append(_dump({"purged": mod.purge_expired_trusted_browsers()}))
            elif op == "get_prefs":
                p = mod.get_user_preferences(req.get("user_id", "usr-admin-primary"))
                out.append(_dump({"preferences": p["preferences"], "user_id": p["user_id"]}))
            elif op == "save_prefs":
                p = mod.save_user_preferences(req.get("user_id", "usr-admin-primary"), req.get("patch", {}))
                out.append(_dump({"preferences": p["preferences"], "user_id": p["user_id"]}))
            elif op == "save_pk":
                r = mod.save_user_passkey(
                    req["credential_id"], req["user_id"], req.get("role", "user"),
                    req.get("public_key_spki", "spki"), req.get("device_name", "dev"),
                    counter=int(req.get("counter", 0)),
                )
                out.append(_dump({
                    "credential_id": r["credential_id"], "device_name": r["device_name"],
                    "role": r["role"], "user_id": r["user_id"],
                }))
            elif op == "get_pk":
                r = mod.get_user_passkey(req["credential_id"])
                if not r:
                    out.append(_dump({"found": False}))
                else:
                    out.append(_dump({
                        "counter": r["counter"], "credential_id": r["credential_id"],
                        "device_name": r["device_name"], "found": True,
                        "role": r["role"], "user_id": r["user_id"],
                    }))
            elif op == "upd_pk":
                mod.update_passkey_usage(req["credential_id"], int(req["counter"]))
                out.append(_dump({"ok": True}))
            elif op == "list_pk":
                rows = mod.list_user_passkeys(req["user_id"])
                out.append(_dump({"items": [
                    {"credential_id": r["credential_id"], "device_name": r["device_name"], "role": r["role"]}
                    for r in rows
                ]}))
            elif op == "revoke_pk":
                out.append(_dump({"ok": mod.revoke_user_passkey(req["credential_id"], req["user_id"])}))
            elif op == "create_user":
                uid_raw = req.get("user_id", "usr-1")
                uuid_box[0] = uid_raw.removeprefix("usr-")
                try:
                    u = mod.create_user(
                        req.get("email", ""), req.get("password", ""),
                        name=req.get("name", ""), role=req.get("role", "user"),
                    )
                    out.append(_dump({
                        "email": u["email"], "name": u["name"], "ok": True,
                        "role": u["role"], "user_id": u["user_id"],
                    }))
                except ValueError as exc:
                    out.append(_dump({"error": "ValueError", "message": str(exc), "ok": False}))
            elif op == "get_user_id":
                u = mod.get_user_by_id(req.get("user_id", ""))
                if not u:
                    out.append(_dump({"found": False}))
                else:
                    out.append(_dump({
                        "email": u["email"], "found": True,
                        "has_pw_hash": "password_hash" in u,
                        "name": u["name"], "user_id": u["user_id"],
                    }))
            elif op == "get_user_email":
                u = mod.get_user_by_email(req.get("email", ""))
                if not u:
                    out.append(_dump({"found": False}))
                else:
                    out.append(_dump({
                        "email": u["email"], "found": True,
                        "has_pw_hash": "password_hash" in u,
                        "name": u["name"], "user_id": u["user_id"],
                    }))
            elif op == "save_guest":
                mod.save_guest_token(req["user_id"], req["token"], ttl_seconds=int(req.get("ttl", 300)))
                out.append(_dump({"ok": True}))
            elif op == "verify_guest":
                try:
                    u = mod.verify_guest_token(req["token"])
                    out.append(_dump({"error": None, "user_id": u}))
                except AttributeError:
                    out.append(_dump({"error": "AttributeError", "user_id": None}))
            elif op == "save_store_batch":
                try:
                    recs = [(r["id"], r["data"]) for r in req.get("records", [])]
                    # Use int timestamps so JSON matches Blood i64 serialization
                    clock[0] = int(clock[0])
                    res = mod.save_user_store_records(req["table"], req["user_id"], recs)
                    out.append(_dump({"ok": True, "records": res}))
                except ValueError as exc:
                    out.append(_dump({"error": "ValueError", "message": str(exc), "ok": False}))
                except PermissionError as exc:
                    out.append(_dump({"error": "PermissionError", "message": str(exc), "ok": False}))
                except mod.UserStoreUnavailable as exc:
                    out.append(_dump({"error": "UserStoreUnavailable", "message": str(exc), "ok": False}))
            elif op == "list_store":
                try:
                    res = mod.list_user_store(req["table"], req["user_id"])
                    out.append(_dump({"ok": True, "records": res}))
                except ValueError as exc:
                    out.append(_dump({"error": "ValueError", "message": str(exc), "ok": False}))
                except mod.UserStoreUnavailable as exc:
                    out.append(_dump({"error": "UserStoreUnavailable", "message": str(exc), "ok": False}))
            elif op == "get_store":
                try:
                    res = mod.get_user_store_record(req["table"], req["user_id"], req["record_id"])
                    out.append(_dump({"ok": True, "record": res}))
                except ValueError as exc:
                    out.append(_dump({"error": "ValueError", "message": str(exc), "ok": False}))
                except mod.UserStoreUnavailable as exc:
                    out.append(_dump({"error": "UserStoreUnavailable", "message": str(exc), "ok": False}))
            elif op == "del_store":
                try:
                    res = mod.delete_user_store_record(req["table"], req["user_id"], req["record_id"])
                    out.append(_dump({"deleted": res, "ok": True}))
                except ValueError as exc:
                    out.append(_dump({"error": "ValueError", "message": str(exc), "ok": False}))
                except mod.UserStoreUnavailable as exc:
                    out.append(_dump({"error": "UserStoreUnavailable", "message": str(exc), "ok": False}))
            elif op == "set_setting":
                mod.set_setting(req["key"], req.get("value"))
                out.append(_dump({"ok": True}))
            elif op == "get_setting":
                v = mod.get_setting(req["key"], req.get("default"))
                out.append(_dump({"value": v}))
            else:
                raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

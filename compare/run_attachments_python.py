#!/usr/bin/env python3
"""Reference Python runner for M40 attachments + doc_extract parity suite."""
from __future__ import annotations

import base64
import copy
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_modules():
    for pkg in ("gateway", "gateway.service"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    s_de = importlib.util.spec_from_file_location("gateway.service.doc_extract", GW / "service" / "doc_extract.py")
    de = importlib.util.module_from_spec(s_de)
    de.__package__ = "gateway.service"
    sys.modules["gateway.service.doc_extract"] = de
    s_de.loader.exec_module(de)

    s_att = importlib.util.spec_from_file_location("gateway.service.attachments", GW / "service" / "attachments.py")
    att = importlib.util.module_from_spec(s_att)
    att.__package__ = "gateway.service"
    sys.modules["gateway.service.attachments"] = att
    s_att.loader.exec_module(att)
    return de, att


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main() -> None:
    de, att = _load_modules()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "decode_attachment_data":
            raw, err = de.decode_attachment_data(req.get("data", ""))
            if err is None and raw is not None:
                print(_dumps({"ok": True, "b64": base64.b64encode(raw).decode("ascii")}))
            else:
                print(_dumps({"ok": False, "error": err or ""}))
            continue

        if op == "sniff_mime":
            raw = base64.b64decode(req.get("data_b64", "")) if req.get("data_b64") else b""
            print(_dumps({"mime": de.sniff_mime(raw, req.get("declared", ""), req.get("name", ""))}))
            continue

        if op == "clean_text":
            print(_dumps({"text": de._clean_text(req.get("text", ""))}))
            continue

        if op == "extract_text":
            raw = base64.b64decode(req.get("data_b64", "")) if req.get("data_b64") else b""
            r = de.extract_text(raw, req.get("mime", ""), req.get("name", ""))
            print(_dumps({"ok": r.ok, "status": r.status, "mime": r.mime, "text": r.text}))
            continue

        if op == "clean_name":
            print(_dumps({"name": att._clean_name(req.get("name", ""))}))
            continue

        if op == "image_magic_matches":
            raw = base64.b64decode(req.get("data_b64", "")) if req.get("data_b64") else b""
            print(_dumps({"matches": att._image_magic_matches(raw, req.get("mime", ""))}))
            continue

        if op == "collect_and_inject":
            msgs = req.get("messages")
            batch = att.collect_attachments(
                msgs,
                max_images=req.get("max_images", att.MAX_IMAGES_PER_REQUEST),
                max_docs=req.get("max_docs", att.MAX_DOCS_PER_REQUEST),
            )
            injected = copy.deepcopy(msgs)
            att.inject_image_parts(injected, batch.image_parts)
            flat_parts = [
                {"index": idx, "url": part["image_url"]["url"]}
                for idx, plist in batch.image_parts
                for part in plist
            ]
            print(_dumps({
                "had_attachments": batch.had_attachments,
                "image_parts": flat_parts,
                "doc_blocks": batch.doc_blocks,
                "notices": batch.notices,
                "injected": injected,
            }))
            continue

        if op == "content_text":
            try:
                t = att.content_text(req.get("content"))
                print(_dumps({"ok": True, "type_error": False, "text": t}))
            except TypeError:
                print(_dumps({"ok": False, "type_error": True, "text": ""}))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

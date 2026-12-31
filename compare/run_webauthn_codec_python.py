#!/usr/bin/env python3
"""Differential parity runner executing the UNMODIFIED vendored Python module:
  - reference/python/gateway_pkg/service/webauthn_codec.py

Stdlib-only; encodes decoded CBOR values into tagged JSON preserving exact
types and Python dict insertion order (including `1` vs `True` key identity).
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MOD_PATH = REPO_ROOT / "reference" / "python" / "gateway_pkg" / "service" / "webauthn_codec.py"

_spec = importlib.util.spec_from_file_location("webauthn_codec_ref", MOD_PATH)
assert _spec and _spec.loader
wc = importlib.util.module_from_spec(_spec)
sys.modules["webauthn_codec_ref"] = wc
_spec.loader.exec_module(wc)


def encode_cbor_val(val: Any) -> dict[str, Any]:
    if val is None:
        return {"t": "null"}
    if isinstance(val, bool):
        return {"t": "bool", "v": val}
    if isinstance(val, int):
        return {"t": "int", "v": str(val)}
    if isinstance(val, bytes):
        return {"t": "bytes", "v": val.hex()}
    if isinstance(val, str):
        return {"t": "str", "v": val}
    if isinstance(val, list):
        return {"t": "list", "v": [encode_cbor_val(x) for x in val]}
    if isinstance(val, dict):
        return {"t": "map", "v": [[encode_cbor_val(k), encode_cbor_val(v)] for k, v in val.items()]}
    raise AssertionError(f"Unexpected CBOR type: {type(val)}")


def handle(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op", "")
    try:
        data = bytes.fromhex(str(req.get("hex", "")))
    except ValueError:
        return {"error": "bad_hex"}

    if op == "cbor_decode":
        pos = int(req.get("pos", 0))
        depth = int(req.get("depth", 0))
        try:
            val, next_pos = wc.cbor_decode(data, pos=pos, depth=depth)
            return {"ok": True, "value": encode_cbor_val(val), "next_pos": next_pos}
        except wc.WebAuthnFormatError as exc:
            return {"ok": False, "error": str(exc)}

    if op == "auth_data":
        try:
            ad = wc.parse_authenticator_data(data)
            return {
                "ok": True,
                "rp_id_hash": ad.rp_id_hash.hex(),
                "flags": ad.flags,
                "user_present": ad.user_present,
                "user_verified": ad.user_verified,
                "sign_count": ad.sign_count,
                "credential_id": None if ad.credential_id is None else ad.credential_id.hex(),
                "cose_key": None if ad.cose_key is None else encode_cbor_val(ad.cose_key),
            }
        except wc.WebAuthnFormatError as exc:
            return {"ok": False, "error": str(exc)}

    if op == "attestation":
        try:
            ad_bytes = wc.parse_attestation_object(data)
            return {"ok": True, "auth_data": ad_bytes.hex()}
        except wc.WebAuthnFormatError as exc:
            return {"ok": False, "error": str(exc)}

    return {"error": "unknown_op"}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            print(json.dumps({"error": "bad_json"}, separators=(",", ":")))
            continue
        print(json.dumps(handle(req), separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

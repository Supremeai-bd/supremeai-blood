#!/usr/bin/env python3
"""Deterministic corpus generator for M30 `webauthn_codec` parity."""
from __future__ import annotations

import json
import pathlib
import struct

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "webauthn_codec.txt"


def cbor_uint(n: int) -> bytes:
    if n < 24:
        return bytes([n])
    if n < 256:
        return bytes([24, n])
    if n < 65536:
        return bytes([25]) + struct.pack(">H", n)
    if n < 2**32:
        return bytes([26]) + struct.pack(">I", n)
    return bytes([27]) + struct.pack(">Q", n)


def cbor_neg(v: int) -> bytes:
    # v < 0; encodes major 1 with (-1 - v)
    raw = -1 - v
    b = cbor_uint(raw)
    return bytes([0x20 | b[0]]) + b[1:]


def cbor_bytes(b: bytes) -> bytes:
    h = cbor_uint(len(b))
    return bytes([0x40 | h[0]]) + h[1:] + b


def cbor_text(s: str) -> bytes:
    raw = s.encode("utf-8")
    h = cbor_uint(len(raw))
    return bytes([0x60 | h[0]]) + h[1:] + raw


def cbor_array(items: list[bytes]) -> bytes:
    h = cbor_uint(len(items))
    return bytes([0x80 | h[0]]) + h[1:] + b"".join(items)


def cbor_map(pairs: list[tuple[bytes, bytes]]) -> bytes:
    h = cbor_uint(len(pairs))
    return bytes([0xA0 | h[0]]) + h[1:] + b"".join(k + v for k, v in pairs)


def main() -> None:
    rows: list[dict] = []

    # 1. CBOR primitives, 1/2/4/8-byte lengths, max uint64 & min -2^64, Unicode text, arrays, maps
    cbor_cases = [
        b"",  # truncated item
        b"\x00",
        b"\x17",
        b"\x18\x05",  # non-minimal uint 5 (UB-123b)
        b"\x18\xff",
        b"\x19\x01\x00",
        b"\x1a\x00\x01\x00\x00",
        b"\x1b\xff\xff\xff\xff\xff\xff\xff\xff",  # 2^64 - 1
        b"\x20",  # -1
        cbor_neg(-7),  # ES256
        cbor_neg(-257),  # RS256
        b"\x3b\xff\xff\xff\xff\xff\xff\xff\xff",  # -2^64
        b"\xf4",  # false
        b"\xf5",  # true
        b"\xf6",  # null
        b"\xf7",  # undefined -> unsupported simple
        b"\xf9\x3c\x00",  # float16 -> unsupported
        b"\x1c",  # reserved length 28
        b"\x9f\xff",  # indefinite array
        b"\x18",  # truncated 1-byte length
        b"\x1a\x00\x01",  # truncated 4-byte length
        cbor_bytes(b"\xde\xad\xbe\xef"),
        b"\x45\x01\x02",  # truncated byte string
        cbor_text("hello বাংলা 🚀"),
        b"\x62\xff\xfe",  # invalid UTF-8
        b"\xc0\x61a",  # tag (major 6) -> unsupported
        # Containers & limits
        cbor_array([cbor_uint(1), cbor_text("x"), b"\xf5", b"\xf6"]),
        cbor_array([cbor_uint(0)] * 64),  # exact MAX_ITEMS=64 OK
        cbor_array([cbor_uint(0)] * 65),  # 65 -> container too large
        # Depth boundary: 8 nested empty arrays = depth 0..8 -> OK; 9 nested -> depth 9 > 8 -> too deep
        b"\x81" * 8 + b"\x80",
        b"\x81" * 9 + b"\x80",
        # UB-123(b): map key collisions {1: "a", True: "b"} and {False: "x", 0: "y"} and duplicate keys
        cbor_map([(cbor_uint(1), cbor_text("a")), (b"\xf5", cbor_text("b"))]),
        cbor_map([(b"\xf4", cbor_text("x")), (cbor_uint(0), cbor_text("y")), (cbor_text("k"), cbor_uint(1)), (cbor_text("k"), cbor_uint(2))]),
        # Unhashable map keys (array / map)
        cbor_map([(b"\x80", cbor_uint(1))]),
        cbor_map([(b"\xa0", cbor_uint(1))]),
    ]
    for raw in cbor_cases:
        rows.append({"op": "cbor_decode", "hex": raw.hex()})

    # Non-zero pos & depth
    rows.append({"op": "cbor_decode", "hex": (b"\x00\x00" + cbor_text("ok")).hex(), "pos": 2, "depth": 0})
    rows.append({"op": "cbor_decode", "hex": b"\x01".hex(), "pos": 0, "depth": 9})

    # 2. parse_authenticator_data
    rp_hash = bytes(range(32))
    aaguid = b"\xaa" * 16
    cred_id = b"\x11\x22\x33\x44\x55\x66\x77\x88"
    es256_cose = cbor_map(
        [
            (cbor_uint(1), cbor_uint(2)),
            (cbor_uint(3), cbor_neg(-7)),
            (cbor_neg(-1), cbor_uint(1)),
            (cbor_neg(-2), b"\x58\x20" + b"\x01" * 32),
            (cbor_neg(-3), b"\x58\x20" + b"\x02" * 32),
        ]
    )
    ad_min = rp_hash + bytes([0x05]) + struct.pack(">I", 42)
    ad_at_ok = rp_hash + bytes([0x45]) + struct.pack(">I", 7) + aaguid + struct.pack(">H", len(cred_id)) + cred_id + es256_cose
    # UB-123(a): trailing garbage after COSE key silently ignored!
    ad_at_trailing = ad_at_ok + b"\xde\xad\xbe\xef"
    ad_too_short = rp_hash + bytes([0x01, 0x00])
    ad_at_short = rp_hash + bytes([0x41]) + struct.pack(">I", 1) + b"\x00" * 10
    ad_cred_zero = rp_hash + bytes([0x41]) + struct.pack(">I", 1) + aaguid + struct.pack(">H", 0)
    ad_cred_1024 = rp_hash + bytes([0x41]) + struct.pack(">I", 1) + aaguid + struct.pack(">H", 1024) + b"\x00" * 1024
    ad_cred_trunc = rp_hash + bytes([0x41]) + struct.pack(">I", 1) + aaguid + struct.pack(">H", 16) + b"\x00" * 4
    ad_not_map = rp_hash + bytes([0x41]) + struct.pack(">I", 1) + aaguid + struct.pack(">H", 4) + b"\x01\x02\x03\x04" + cbor_array([cbor_uint(1)])

    for ad in [ad_min, ad_at_ok, ad_at_trailing, ad_too_short, ad_at_short, ad_cred_zero, ad_cred_1024, ad_cred_trunc, ad_not_map]:
        rows.append({"op": "auth_data", "hex": ad.hex()})

    # 3. parse_attestation_object (valid, trailing bytes UB-123a, missing authData, wrong type, non-map)
    att_ok = cbor_map([(cbor_text("fmt"), cbor_text("none")), (cbor_text("authData"), cbor_bytes(ad_at_ok)), (cbor_text("attStmt"), cbor_map([]))])
    att_trailing = att_ok + b"\xff\xff"
    att_no_ad = cbor_map([(cbor_text("fmt"), cbor_text("none"))])
    att_str_ad = cbor_map([(cbor_text("authData"), cbor_text("not-bytes"))])
    att_arr = cbor_array([cbor_bytes(ad_min)])
    for att in [att_ok, att_trailing, att_no_ad, att_str_ad, att_arr, b""]:
        rows.append({"op": "attestation", "hex": att.hex()})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} ops to {OUT}")


if __name__ == "__main__":
    main()

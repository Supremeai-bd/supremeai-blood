#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M40 attachments + doc_extract parity suite."""
from __future__ import annotations

import base64
import io
import json
import zipfile
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "attachments.txt"


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _make_docx(xml_text: str, compress: int = zipfile.ZIP_DEFLATED, include_doc: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compress) as zf:
        if include_doc:
            zi = zipfile.ZipInfo("word/document.xml", date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = compress
            zf.writestr(zi, xml_text.encode("utf-8"))
        else:
            zi = zipfile.ZipInfo("other.txt", date_time=(2026, 1, 1, 0, 0, 0))
            zf.writestr(zi, b"nothing")
    return buf.getvalue()


def main() -> None:
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR"
    jpg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF"
    gif87_bytes = b"GIF87a\x01\x00\x01\x00"
    gif89_bytes = b"GIF89a\x01\x00\x01\x00"
    webp_bytes = b"RIFF\x10\x00\x00\x00WEBPVP8 "
    wave_bytes = b"RIFF\x10\x00\x00\x00WAVEfmt "
    bmp_bytes = b"BM\x36\x00\x00\x00"
    tiff_le = b"II*\x00\x08\x00\x00\x00"
    tiff_be = b"MM\x00*\x00\x00\x00\x08"
    avif_bytes = b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00"
    svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'

    pdf_plain = (
        b"%PDF-1.4\n1 0 obj\n<<>>\nstream\n"
        b"BT (Hello \\(PDF\\) \\101\\nLine2) Tj [<576f726c64> -20 (!!)] TJ (Quote)' ET\n"
        b"endstream\nendobj\n"
    )
    pdf_flate_stream = zlib.compress(
        b"BT (Compressed FlateDecode Stream) Tj <feff0042006f006d> Tj ET"
    )
    pdf_flate = b"%PDF-1.5\n1 0 obj\n<< /Filter /FlateDecode >>\nstream\r\n" + pdf_flate_stream + b"\r\nendstream\nendobj\n"
    pdf_scanned = b"%PDF-1.4\n1 0 obj\n<<>>\nstream\n/Im0 Do\nendstream\nendobj\n"

    docx_deflated = _make_docx(
        '<w:document><w:body>'
        '<w:p><w:r><w:t>Hello &amp; Welcome &lt;SupremeAI&gt;</w:t></w:r></w:p>'
        '<w:p><w:r><w:t xml:space="preserve">Second paragraph &#x27;quoted&#x27; &#65;</w:t></w:r></w:p>'
        '</w:body></w:document>',
        compress=zipfile.ZIP_DEFLATED,
    )
    docx_stored = _make_docx(
        '<w:document><w:body><w:p><w:r><w:t>Stored XML</w:t></w:r></w:p></w:body></w:document>',
        compress=zipfile.ZIP_STORED,
    )
    docx_missing_xml = _make_docx("", include_doc=False)
    docx_empty = _make_docx("<w:document><w:body><w:p/></w:body></w:document>")

    cases: list[dict] = [
        # decode_attachment_data
        {"op": "decode_attachment_data", "data": ""},
        {"op": "decode_attachment_data", "data": "   \t\n  "},
        {"op": "decode_attachment_data", "data": "aGVs\nbG8="},
        {"op": "decode_attachment_data", "data": "data:text/plain;base64,aGk="},
        {"op": "decode_attachment_data", "data": "DATA:text/plain;base64,aGk="},  # UB-166a
        {"op": "decode_attachment_data", "data": "data:text/plain;base64"},
        {"op": "decode_attachment_data", "data": "AB=="},
        {"op": "decode_attachment_data", "data": "not-valid-b64!"},
        {"op": "decode_attachment_data", "data": "===="},
        # sniff_mime
        {"op": "sniff_mime", "data_b64": _b64(b"%PDF-1.7\n"), "declared": "text/plain", "name": "a.txt"},
        {"op": "sniff_mime", "data_b64": _b64(b"PK\x03\x04rest"), "declared": "", "name": "report.DOCX"},
        {"op": "sniff_mime", "data_b64": _b64(b"PK\x03\x04rest"), "declared": "", "name": "archive.zip"},
        {"op": "sniff_mime", "data_b64": _b64(b"hello"), "declared": "text/markdown; charset=utf-8", "name": "doc"},
        {"op": "sniff_mime", "data_b64": _b64(b"hello"), "declared": "", "name": "data.json"},
        {"op": "sniff_mime", "data_b64": _b64(b"hello"), "declared": "", "name": "unknown.bin"},
        # clean_text
        {"op": "clean_text", "text": "  line1 \t\r\n\r\n\r\nline2\x00\x07\x1fend   \n\n\n\nlast  "},
        {"op": "clean_text", "text": "\x00\x01\x02   "},
        # extract_text (plain, BOM, UTF-16LE, UTF-16BE, Latin-1, PDF plain/flate/scanned, DOCX, unsupported)
        {"op": "extract_text", "data_b64": "", "mime": "text/plain", "name": "empty.txt"},
        {"op": "extract_text", "data_b64": _b64(b"\xef\xbb\xbf# Heading\r\n\r\n\r\nBody  "), "mime": "text/markdown", "name": "a.md"},  # UB-166c
        {"op": "extract_text", "data_b64": _b64(b"\xff\xfe" + "UTF16 LE বাংলা".encode("utf-16-le")), "mime": "text/plain", "name": "u16le.txt"},
        {"op": "extract_text", "data_b64": _b64(b"\xfe\xff" + "UTF16 BE".encode("utf-16-be")), "mime": "text/plain", "name": "u16be.txt"},
        {"op": "extract_text", "data_b64": _b64(b"\x80\x81\x82"), "mime": "text/plain", "name": "lat.txt"},
        {"op": "extract_text", "data_b64": _b64(pdf_plain), "mime": "application/pdf", "name": "plain.pdf"},
        {"op": "extract_text", "data_b64": _b64(pdf_flate), "mime": "application/pdf", "name": "flate.pdf"},
        {"op": "extract_text", "data_b64": _b64(pdf_scanned), "mime": "application/pdf", "name": "scan.pdf"},
        {"op": "extract_text", "data_b64": _b64(docx_deflated), "mime": "", "name": "notes.docx"},
        {"op": "extract_text", "data_b64": _b64(docx_stored), "mime": "", "name": "stored.docx"},
        {"op": "extract_text", "data_b64": _b64(docx_missing_xml), "mime": "", "name": "bad.docx"},
        {"op": "extract_text", "data_b64": _b64(docx_empty), "mime": "", "name": "empty.docx"},
        {"op": "extract_text", "data_b64": _b64(b"not a zip"), "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "name": "corrupt.docx"},
        {"op": "extract_text", "data_b64": _b64(b"\x00\x01\x02\x03"), "mime": "application/octet-stream", "name": "bin.dat"},
        # clean_name
        {"op": "clean_name", "name": ""},
        {"op": "clean_name", "name": "  my\x00file\nname\x7f.pdf  "},
        {"op": "clean_name", "name": "a" * 250},
        # image_magic_matches
        {"op": "image_magic_matches", "data_b64": _b64(png_bytes), "mime": "image/png"},
        {"op": "image_magic_matches", "data_b64": _b64(png_bytes), "mime": "image/jpeg"},
        {"op": "image_magic_matches", "data_b64": _b64(jpg_bytes), "mime": "image/jpg"},
        {"op": "image_magic_matches", "data_b64": _b64(gif87_bytes), "mime": "image/gif"},
        {"op": "image_magic_matches", "data_b64": _b64(gif89_bytes), "mime": "image/gif"},
        {"op": "image_magic_matches", "data_b64": _b64(webp_bytes), "mime": "image/webp"},
        {"op": "image_magic_matches", "data_b64": _b64(wave_bytes), "mime": "image/webp"},
        {"op": "image_magic_matches", "data_b64": _b64(bmp_bytes), "mime": "image/bmp"},
        {"op": "image_magic_matches", "data_b64": _b64(tiff_le), "mime": "image/tiff"},
        {"op": "image_magic_matches", "data_b64": _b64(tiff_be), "mime": "image/tiff"},
        {"op": "image_magic_matches", "data_b64": _b64(avif_bytes), "mime": "image/avif"},
        {"op": "image_magic_matches", "data_b64": _b64(svg_bytes), "mime": "image/svg+xml"},
        # collect_and_inject
        {"op": "collect_and_inject", "messages": [{"role": "user", "content": "plain chat"}]},
        {
            "op": "collect_and_inject",
            "messages": [
                {
                    "role": "user",
                    "content": "describe this",
                    "attachment": {"name": "photo.jpg", "mimeType": "image/jpg", "data": _b64(jpg_bytes)},
                }
            ],
        },
        {
            "op": "collect_and_inject",
            "max_images": 1,
            "max_docs": 1,
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "text", "text": "multi"}],
                    "attachments": [
                        {"name": "a.png", "mimeType": "image/png", "data": _b64(png_bytes)},
                        {"name": "b.png", "mimeType": "image/png", "data": _b64(png_bytes)},
                        {"name": "fake.png", "mimeType": "image/png", "data": _b64(b"not png")},
                        {"name": "bad.txt", "mimeType": "text/plain", "data": "!!!notb64"},
                        {"name": "doc1.pdf", "mimeType": "application/pdf", "data": _b64(pdf_flate)},
                        {"name": "doc2.txt", "mimeType": "text/plain", "extractedText": "extra doc"},
                    ],
                }
            ],
        },
        {
            "op": "collect_and_inject",
            "messages": [
                {
                    "role": "user",
                    "content": "",
                    "attachments": [
                        {"name": "ocr.png", "mimeType": "image/png", "extractedText": "OCR text"},  # UB-166b
                        {"name": "scan.pdf", "mimeType": "application/pdf", "data": _b64(pdf_scanned)},
                        {"name": "empty.txt", "mimeType": "text/plain"},
                        {"name": "evil.svg", "mimeType": "image/svg+xml", "data": _b64(svg_bytes)},
                    ],
                }
            ],
        },
        # content_text
        {"op": "content_text", "content": "simple string"},
        {"op": "content_text", "content": [{"type": "text", "text": "line1"}, {"type": "image_url", "image_url": {"url": "x"}}, {"type": "text", "text": "line2"}]},
        {"op": "content_text", "content": [{"type": "text", "text": 123}]},  # UB-166d
        {"op": "content_text", "content": [{"type": "text", "text": 0}, {"type": "text", "text": False}, {"type": "text", "text": "ok"}]},
        {"op": "content_text", "content": 42},
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

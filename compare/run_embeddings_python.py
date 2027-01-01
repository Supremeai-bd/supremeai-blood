#!/usr/bin/env python3
"""Reference Python runner for M39 embeddings parity suite."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import math
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GW = ROOT / "reference" / "python" / "gateway_pkg"


def _load_embeddings():
    for pkg in ("gateway", "gateway.service"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m

    pool = types.ModuleType("gateway.service.pool")
    pool.configured_provider_key = lambda p: ""
    pool.primary_key_env = lambda p: f"{p.upper()}_API_KEY"
    sys.modules["gateway.service.pool"] = pool

    spec_inp = importlib.util.spec_from_file_location("gateway.service.openai_input", GW / "service" / "openai_input.py")
    m_inp = importlib.util.module_from_spec(spec_inp)
    m_inp.__package__ = "gateway.service"
    sys.modules["gateway.service.openai_input"] = m_inp
    spec_inp.loader.exec_module(m_inp)

    spec = importlib.util.spec_from_file_location("gateway.service.embeddings", GW / "service" / "embeddings.py")
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "gateway.service"
    sys.modules["gateway.service.embeddings"] = mod
    spec.loader.exec_module(mod)
    return mod


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _fmt6(x: float) -> str:
    return f"{x:.6f}"


def main() -> None:
    emb = _load_embeddings()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req.get("op", "")

        if op == "env_positive_int":
            os.environ["__PARITY_TEST_ENV_INT"] = req.get("raw", "")
            val = emb._env_positive_int("__PARITY_TEST_ENV_INT", req.get("default", 10))
            print(_dumps({"value": val}))
            continue

        if op == "estimate_tokens":
            print(_dumps({"tokens": emb.estimate_tokens(req.get("text", ""))}))
            continue

        if op == "local_vector":
            vec = emb._local_vector(req.get("text", ""))
            b64 = emb.encode_vector_base64(vec)
            norm = math.sqrt(sum(v * v for v in vec))
            nonzero = sum(1 for v in vec if v != 0.0)
            print(_dumps({"dim": len(vec), "nonzero": nonzero, "norm": _fmt6(norm), "b64": b64}))
            continue

        if op == "validate_inputs":
            old_mi, old_mc = emb.MAX_INPUTS_PER_REQUEST, emb.MAX_CHARS_PER_INPUT
            emb.MAX_INPUTS_PER_REQUEST = req.get("max_inputs", 2048)
            emb.MAX_CHARS_PER_INPUT = req.get("max_chars", 8192)
            try:
                items = emb._validate_inputs(req.get("inputs"))
                print(_dumps({"ok": True, "items": items, "error": ""}))
            except ValueError as exc:
                print(_dumps({"ok": False, "items": [], "error": str(exc)}))
            finally:
                emb.MAX_INPUTS_PER_REQUEST, emb.MAX_CHARS_PER_INPUT = old_mi, old_mc
            continue

        if op == "resolve_provider":
            os.environ["SUPREMEAI_EMBEDDINGS_PROVIDER"] = req.get("env_provider", "local")
            try:
                prov, mod = emb._resolve_provider(req.get("model", ""))
                print(_dumps({"ok": True, "provider": prov, "model": mod, "error": ""}))
            except ValueError as exc:
                print(_dumps({"ok": False, "provider": "", "model": "", "error": str(exc)}))
            continue

        if op == "encode_vector_base64":
            print(_dumps({"b64": emb.encode_vector_base64(req.get("vector", []))}))
            continue

        if op == "embed_local_response":
            os.environ["SUPREMEAI_EMBEDDINGS_PROVIDER"] = req.get("env_provider", "local")
            old_mi, old_mc = emb.MAX_INPUTS_PER_REQUEST, emb.MAX_CHARS_PER_INPUT
            emb.MAX_INPUTS_PER_REQUEST = req.get("max_inputs", 2048)
            emb.MAX_CHARS_PER_INPUT = req.get("max_chars", 8192)
            enc_fmt = req.get("encoding_format", "base64")
            try:
                texts = emb._validate_inputs(req.get("inputs"))
                if enc_fmt not in ("float", "base64"):
                    raise ValueError("encoding_format must be 'float' or 'base64'")
                prov, resolved = emb._resolve_provider(req.get("model", ""))
                prompt_tokens = sum(emb.estimate_tokens(t) for t in texts)
                if prov == "gemini":
                    print(_dumps({"ok": True, "provider": "gemini", "model": resolved, "prompt_tokens": prompt_tokens}))
                else:
                    outcome = asyncio.run(emb.embed_texts(req.get("inputs"), req.get("model", ""), encoding_format=enc_fmt))
                    resp = emb.build_response(outcome, encoding_format=enc_fmt)
                    print(_dumps({"ok": True, "provider": "local", "response": resp}))
            except ValueError as exc:
                print(_dumps({"ok": False, "error": str(exc)}))
            finally:
                emb.MAX_INPUTS_PER_REQUEST, emb.MAX_CHARS_PER_INPUT = old_mi, old_mc
            continue

        if op == "build_response":
            outcome = emb.EmbeddingOutcome(
                vectors=req.get("vectors", []),
                model=req.get("model", emb.LOCAL_MODEL),
                prompt_tokens=req.get("prompt_tokens", 1),
                provider=req.get("provider", "local"),
                degraded=req.get("degraded", True),
            )
            resp = emb.build_response(outcome, encoding_format=req.get("encoding_format", "float"))
            print(_dumps(resp))
            continue

        print(_dumps({"error": "unknown_op"}))


if __name__ == "__main__":
    main()

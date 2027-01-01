#!/usr/bin/env python3
"""Generate deterministic JSONL corpus for M39 embeddings parity suite."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "corpus" / "embeddings.txt"


def main() -> None:
    cases: list[dict] = [
        # _env_positive_int
        {"op": "env_positive_int", "raw": "", "default": 2048},
        {"op": "env_positive_int", "raw": "  512  ", "default": 2048},
        {"op": "env_positive_int", "raw": "+1_024", "default": 2048},
        {"op": "env_positive_int", "raw": "0", "default": 2048},
        {"op": "env_positive_int", "raw": "-7", "default": 2048},
        {"op": "env_positive_int", "raw": "1__0", "default": 2048},
        {"op": "env_positive_int", "raw": "_10", "default": 2048},
        {"op": "env_positive_int", "raw": "abc", "default": 8192},
        # estimate_tokens
        {"op": "estimate_tokens", "text": ""},
        {"op": "estimate_tokens", "text": "   ---___!!!   "},
        {"op": "estimate_tokens", "text": "Hello_world foo-bar 2026"},
        {"op": "estimate_tokens", "text": "Café résumé naïve über"},
        {"op": "estimate_tokens", "text": "বাংলা ভাষা 2026"},
        {"op": "estimate_tokens", "text": "কাক কাক বাংলা"},
        # local_vector (384-dim signed multi-probe MD5 + sublinear TF + L2 norm)
        {"op": "local_vector", "text": ""},
        {"op": "local_vector", "text": "a the is of and to in for"},
        {"op": "local_vector", "text": "বাংলা ভাষা"},
        {"op": "local_vector", "text": "বাংলাদেশের রাজনীতি 2026"},
        {"op": "local_vector", "text": "SupremeAI gateway embeddings"},
        {"op": "local_vector", "text": "repeat repeat repeat unique token"},
        {"op": "local_vector", "text": "Café résumé naïve café CAFÉ"},
        {"op": "local_vector", "text": "x y z single chars with alpha beta gamma"},
        {"op": "local_vector", "text": "multi_underscore_words and hyphen-separated-words 12345"},
        # validate_inputs
        {"op": "validate_inputs", "inputs": "hello world"},
        {"op": "validate_inputs", "inputs": ["alpha", "beta", "gamma"]},
        {"op": "validate_inputs", "inputs": []},
        {"op": "validate_inputs", "inputs": "   \t\n  "},
        {"op": "validate_inputs", "inputs": ["ok", "   "]},
        {"op": "validate_inputs", "inputs": 12345},
        {"op": "validate_inputs", "inputs": ["ok", 42]},
        {"op": "validate_inputs", "inputs": ["a", "b", "c"], "max_inputs": 2},
        {"op": "validate_inputs", "inputs": ["abcdef"], "max_chars": 5},
        {"op": "validate_inputs", "inputs": ["ééééé"], "max_chars": 5},
        {"op": "validate_inputs", "inputs": ["éééééé"], "max_chars": 5},
        # resolve_provider
        {"op": "resolve_provider", "model": "", "env_provider": "local"},
        {"op": "resolve_provider", "model": "local", "env_provider": "local"},
        {"op": "resolve_provider", "model": "supremeai-embed", "env_provider": "local"},
        {"op": "resolve_provider", "model": "supremeai-embed-local-384", "env_provider": "local"},
        {"op": "resolve_provider", "model": "", "env_provider": "gemini"},
        {"op": "resolve_provider", "model": "LOCAL", "env_provider": "GEMINI"},
        {"op": "resolve_provider", "model": "text-embedding-004", "env_provider": "local"},
        {"op": "resolve_provider", "model": "text-embedding-004", "env_provider": "gemini"},
        {"op": "resolve_provider", "model": "re-embedded", "env_provider": "gemini"},
        {"op": "resolve_provider", "model": "re-embedded", "env_provider": "local"},
        {"op": "resolve_provider", "model": "gpt-4o", "env_provider": "gemini"},
        # encode_vector_base64
        {"op": "encode_vector_base64", "vector": []},
        {"op": "encode_vector_base64", "vector": [0.0, 1.0, -1.0, 0.5, -0.25, 3.5]},
        # embed_local_response (end-to-end local path + validation + gemini dispatch)
        {"op": "embed_local_response", "inputs": "hello supremeai", "model": "", "encoding_format": "base64", "env_provider": "local"},
        {"op": "embed_local_response", "inputs": ["first doc", "second doc"], "model": "local", "encoding_format": "base64", "env_provider": "local"},
        {"op": "embed_local_response", "inputs": "hello", "model": "", "encoding_format": "xml", "env_provider": "local"},
        {"op": "embed_local_response", "inputs": "hello world", "model": "text-embedding-004", "encoding_format": "float", "env_provider": "gemini"},
        {"op": "embed_local_response", "inputs": "hello world", "model": "gpt-4o", "encoding_format": "float", "env_provider": "local"},
        # build_response
        {"op": "build_response", "vectors": [[0.5, -0.25, 0.0]], "model": "supremeai-embed-local-384", "prompt_tokens": 3, "provider": "local", "degraded": True, "encoding_format": "float"},
        {"op": "build_response", "vectors": [[0.5, -0.25, 0.0], [1.0, 2.0, -3.5]], "model": "text-embedding-004", "prompt_tokens": 7, "provider": "gemini", "degraded": False, "encoding_format": "base64"},
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(cases)} ops to {OUT}")


if __name__ == "__main__":
    main()

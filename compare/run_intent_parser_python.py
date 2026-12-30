#!/usr/bin/env python3
"""Reference side of the intent_parser parity harness (upstream intent_parser.py, unchanged).

The copy is reference/python/adaptive_pkg/intent_parser.py. Stubbed: `core.monitoring.logging_config.logger`
(the logger is a side effect). The model router is not used: only `parse_meta_cognition` and `extract_context` run.
Script lines: see intent_parser_harness.blood.
"""
import asyncio
import logging
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python", "adaptive_pkg"))

_core = types.ModuleType("core")
_mon = types.ModuleType("core.monitoring")
_lc = types.ModuleType("core.monitoring.logging_config")
_lc.logger = logging.getLogger("intent-parser-corpus")
_lc.logger.addHandler(logging.NullHandler())
_lc.logger.propagate = False
sys.modules.update({"core": _core, "core.monitoring": _mon, "core.monitoring.logging_config": _lc})

from intent_parser import IntentParser  # noqa: E402  (upstream, unchanged)


def b(x) -> str:
    return "true" if x else "false"


def canon(d: dict) -> str:
    return "{" + ", ".join(f'"{k}": "{v}"' for k, v in d.items()) + "}"


def render(a) -> str:
    limits = "|".join(a.boundary_limitations) or "-"
    clar = a.clarification_question if a.clarification_question is not None else "-"
    contract = a.specialist_task_contract
    return (f"intent={a.core_intent} ambiguous={b(a.is_ambiguous)} clarify={clar} "
            f"local={b(a.can_solve_locally)} delegate={a.delegation_target} "
            f"destructive={b(a.is_destructive_or_sensitive)} goal={a.underlying_goal} "
            f"limits={limits} why={a.why_delegated} guidance={a.synthesis_guidance} "
            f"contract={canon(contract)}")


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    parser = IntentParser(model_router=None)
    hist: list[dict] = []
    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        try:
            if op == "msg":
                hist.append({"role": f[1], "content": f[2]})
                out.append("")  # one output line per op (the parity check counts lines)
            elif op == "parse":
                a = parser.parse_meta_cognition(f[1], list(hist))
                hist = []
                out.append(render(a))
            elif op == "ctx":
                data = dict(p.split("=", 1) for p in f[1:])
                c = asyncio.run(IntentParser.extract_context(data))
                theme = c["theme_preference"] if c["theme_preference"] is not None else "-"
                model = c["model_preference"] if c["model_preference"] is not None else "-"
                out.append(f"source={c['source']} modified={','.join(c['modified_fields'])} "
                           f"theme={theme} model={model}")
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

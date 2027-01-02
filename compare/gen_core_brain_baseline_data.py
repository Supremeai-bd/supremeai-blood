#!/usr/bin/env python3
"""Generate `core_brain_baseline_data.blood` from vendored Brain JSON baselines."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAIN = ROOT / "reference" / "python" / "core_pkg" / "services" / "brain"
OUT = ROOT / "core_brain_baseline_data.blood"


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def main() -> None:
    tv = json.loads((BRAIN / "trusted_verifiers_baseline.json").read_text(encoding="utf-8"))
    tg = json.loads((BRAIN / "teaching_guard_baseline.json").read_text(encoding="utf-8"))
    lines = [
        "/// Generated from `reference/python/core_pkg/services/brain/{trusted_verifiers,teaching_guard}_baseline.json`.",
        "/// Do not edit manually; regenerate via `python3 compare/gen_core_brain_baseline_data.py`.",
        "namespace core_brain_baseline_data",
        "",
        "pub struct GoldenGuardCase {",
        "    pub id: str,",
        "    pub task: str,",
        "    pub intent: str,",
        "}",
        "",
        "pub fn baseline_trusted_verifiers() -> Vec<str> {",
        "    [",
    ]
    for v in tv.get("verifiers", []):
        if isinstance(v, str) and v.strip():
            lines.append(f'        "{_esc(v.strip())}",')
    lines.extend([
        "    ]",
        "}",
        "",
        "pub fn baseline_golden_guard_cases() -> Vec<GoldenGuardCase> {",
        "    [",
    ])
    for c in tg.get("cases", []):
        cid = _esc(str(c.get("id", "")))
        task = _esc(str(c.get("task", "")))
        intent = _esc(str(c.get("intent", "")))
        lines.append(f'        GoldenGuardCase {{ id: "{cid}", task: "{task}", intent: "{intent}" }},')
    lines.extend([
        "    ]",
        "}",
        "",
    ])
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {len(tg.get('cases', []))} golden cases to {OUT}")


if __name__ == "__main__":
    main()

"""Run a model_churn_gate parity script against vendored apps/gateway/model_churn_gate.py."""

from __future__ import annotations

import json
import math
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reference" / "python"))

from gateway_pkg import model_churn_gate as mcg


def fmt_f64_6(v: float) -> str:
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    clean = 0.0 if v == 0.0 else v
    return f"{clean:.6f}"


def join_or_dash(xs: list[str], sep: str) -> str:
    return "-" if not xs else sep.join(xs)


def split_first_eq(s: str) -> tuple[str, str]:
    idx = s.find("=")
    if idx < 0:
        return s, ""
    return s[:idx], s[idx + 1 :]


def parse_files(fields: list[str], start: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for raw in fields[start:]:
        if raw and raw != "-":
            out.append(split_first_eq(raw))
    return out


def op_validate_ledger(f: list[str]) -> str:
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "ledger.json"
        p.write_text(f[1], encoding="utf-8")
        try:
            mcg.load_ledger(p)
            return "valid"
        except (ValueError, json.JSONDecodeError) as exc:
            return f"invalid\t{exc}"


def op_eval(f: list[str]) -> str:
    cand = json.loads(f[1])
    ledger = json.loads(f[2])
    v = mcg.evaluate_bump(cand, ledger)
    allowed_s = "1" if v.allowed else "0"
    base_s = "<NONE>" if v.baseline_id is None else str(v.baseline_id)
    if not v.metrics:
        metrics_s = "none"
    else:
        metrics_s = f"{fmt_f64_6(v.metrics['output_growth'])},{fmt_f64_6(v.metrics['churn_ratio'])}"
    reasons_s = join_or_dash(list(v.reasons), " || ")
    line = mcg._verdict_line(v)
    return (
        f"allowed={allowed_s}\tkind={v.kind}\tmodel={v.model_id}\tbase={base_s}"
        f"\tmetrics={metrics_s}\treasons={reasons_s}\tline={line}"
    )


def op_slot_diff(f: list[str]) -> str:
    old_reg = json.loads(f[1])
    new_reg = json.loads(f[2])
    changes, notes = mcg.registry_slot_changes(old_reg, new_reg)
    ch_parts = [f"{c.provider}.{c.slot}:{c.old_model}->{c.new_model}" for c in changes]
    return f"changes={join_or_dash(ch_parts, ';')}\tnotes={join_or_dash(notes, ' || ')}"


def op_load_cands(f: list[str]) -> str:
    files = parse_files(f, 1)
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        d = root / mcg.CANDIDATE_DIR
        d.mkdir(parents=True, exist_ok=True)
        for name, content in files:
            (d / name).write_text(content, encoding="utf-8")
        cands, errors = mcg.load_candidates(root)
    keys = [f"{m}|{b}" for (m, b) in cands.keys()]
    return f"keys={join_or_dash(keys, ';')}\terrors={join_or_dash(errors, ' || ')}"


def op_run_check(f: list[str]) -> str:
    files = parse_files(f, 2)
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        ledger_p = root / mcg.LEDGER_PATH
        ledger_p.parent.mkdir(parents=True, exist_ok=True)
        ledger_p.write_text(f[1], encoding="utf-8")
        cand_dir = root / mcg.CANDIDATE_DIR
        cand_dir.mkdir(parents=True, exist_ok=True)
        for name, content in files:
            (cand_dir / name).write_text(content, encoding="utf-8")
        failures = mcg.run_check(root)
    return f"failures={join_or_dash(failures, ' || ')}"


def op_run_diff_check(f: list[str]) -> str:
    old_reg = json.loads(f[1])
    new_reg = json.loads(f[2])
    files = parse_files(f, 4)
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        ledger_p = root / mcg.LEDGER_PATH
        ledger_p.parent.mkdir(parents=True, exist_ok=True)
        ledger_p.write_text(f[3], encoding="utf-8")
        cand_dir = root / mcg.CANDIDATE_DIR
        cand_dir.mkdir(parents=True, exist_ok=True)
        for name, content in files:
            (cand_dir / name).write_text(content, encoding="utf-8")
        failures, info = mcg.run_diff_check(old_reg, new_reg, root)
    return f"failures={join_or_dash(failures, ' || ')}\tinfo={join_or_dash(info, ' || ')}"


def main() -> int:
    out: list[str] = []
    for raw in sys.stdin.read().splitlines():
        if not raw or raw.startswith("#"):
            continue
        f = raw.split("\t")
        op = f[0]
        if op == "validate_ledger":
            out.append(op_validate_ledger(f))
        elif op == "eval":
            out.append(op_eval(f))
        elif op == "slot_diff":
            out.append(op_slot_diff(f))
        elif op == "load_cands":
            out.append(op_load_cands(f))
        elif op == "run_check":
            out.append(op_run_check(f))
        elif op == "run_diff_check":
            out.append(op_run_diff_check(f))
        else:
            out.append(f"unknown {op}")
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

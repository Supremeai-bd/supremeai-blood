"""Generate deterministic parity corpus for model_churn_gate."""

from __future__ import annotations

import json
import pathlib
import random

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "model_churn_gate.txt"


def j(obj: object) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def make_ledger(entries: dict, schema: object = "model-churn-ledger/1") -> dict:
    return {"schema": schema, "entries": entries}


def main() -> None:
    rng = random.Random(20260404)
    lines: list[str] = [
        "# model_churn_gate parity corpus (seeded deterministic)",
    ]

    # 1. validate_ledger
    ledger_cases: list[object] = [
        make_ledger({}),
        make_ledger({"m1": {"output_tokens": 100, "diff_files_changed": 2, "task_set_id": "t1"}}),
        [],
        123,
        "bad",
        None,
        True,
        {"schema": "model-churn-ledger/2", "entries": {}},
        {"schema": "it's bad", "entries": {}},
        {"schema": "say \"hi\" and 'bye'", "entries": {}},
        {"schema": None, "entries": {}},
        {"entries": {}},
        {"schema": "model-churn-ledger/1", "entries": []},
        {"schema": "model-churn-ledger/1", "entries": None},
        {"schema": "model-churn-ledger/1"},
    ]
    for lc in ledger_cases:
        lines.append(f"validate_ledger\t{j(lc)}")

    # 2. evaluate_bump: structured edge cases + UB-042/043/044
    base_ledger = make_ledger(
        {
            "old-m": {
                "output_tokens": 1000,
                "diff_files_changed": 2,
                "task_set_id": "t1",
                "quality_score": 0.80,
            },
            "no-qual": {
                "output_tokens": 1000,
                "diff_files_changed": 4,
                "task_set_id": "t1",
            },
            "bad-qual": {
                "output_tokens": 1000,
                "diff_files_changed": 4,
                "task_set_id": "t1",
                "quality_score": "high",
            },
            "zero-out": {
                "output_tokens": 0,
                "diff_files_changed": 2,
                "task_set_id": "t1",
            },
            "neg-out": {
                "output_tokens": -5,
                "diff_files_changed": 2,
                "task_set_id": "t1",
            },
            "false-out": {
                "output_tokens": False,
                "diff_files_changed": 2,
                "task_set_id": "t1",
            },
            "str-out": {
                "output_tokens": "1000",
                "diff_files_changed": 2,
                "task_set_id": "t1",
            },
            "zero-churn": {
                "output_tokens": 1000,
                "diff_files_changed": 0,
                "task_set_id": "t1",
            },
            "neg-churn": {
                "output_tokens": 1000,
                "diff_files_changed": -1,
                "task_set_id": "t1",
            },
            "str-churn": {
                "output_tokens": 1000,
                "diff_files_changed": "2",
                "task_set_id": "t1",
            },
            "missing-fields": {
                "output_tokens": 1000,
            },
            "not-an-obj": "oops",
            "int-ts": {
                "output_tokens": 1000,
                "diff_files_changed": 2,
                "task_set_id": 1,
            },
            "": {
                "output_tokens": 1000,
                "diff_files_changed": 2,
                "task_set_id": "",
            },
        }
    )

    eval_cases: list[tuple[object, object]] = [
        # Malformed candidate / ledger
        (["not", "obj"], base_ledger),
        ("str", base_ledger),
        (None, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m"}, []),
        ({"model_id": "n", "baseline_id": "old-m"}, {"schema": "model-churn-ledger/1", "entries": []}),
        ({"model_id": "n", "baseline_id": "old-m"}, {"schema": "model-churn-ledger/1"}),
        ({}, base_ledger),
        ({"model_id": "n"}, base_ledger),
        ({"model_id": "n", "baseline_id": None, "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": None, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        # No baseline / non-object / non-string baseline_id
        ({"model_id": "n", "baseline_id": "missing", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "not-an-obj", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": 123, "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": True, "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "it's missing", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        # Malformed baseline
        ({"model_id": "n", "baseline_id": "missing-fields", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        # Task set mismatch & numeric equivalence
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1000, "diff_files_changed": 2, "task_set_id": "t2"}, base_ledger),
        ({"model_id": "n", "baseline_id": "int-ts", "output_tokens": 1000, "diff_files_changed": 2, "task_set_id": 1.0}, base_ledger),
        ({"model_id": "n", "baseline_id": "int-ts", "output_tokens": 1000, "diff_files_changed": 2, "task_set_id": True}, base_ledger),
        ({"model_id": "n", "baseline_id": "int-ts", "output_tokens": 1000, "diff_files_changed": 2, "task_set_id": "1"}, base_ledger),
        # Degenerate baselines
        ({"model_id": "n", "baseline_id": "zero-out", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "neg-out", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "false-out", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "str-out", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "zero-churn", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "neg-churn", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "str-churn", "output_tokens": 100, "diff_files_changed": 1, "task_set_id": "t1"}, base_ledger),
        # Bad candidate metrics
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": -1, "diff_files_changed": 2, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1000, "diff_files_changed": -0.1, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": "1000", "diff_files_changed": 2, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1000, "diff_files_changed": "2", "task_set_id": "t1"}, base_ledger),
        # Exact budget boundaries
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 0, "diff_files_changed": 0, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1000, "diff_files_changed": 2, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1299.9, "diff_files_changed": 3.999, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1300, "diff_files_changed": 4, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1300.1, "diff_files_changed": 4, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1300, "diff_files_changed": 4.001, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1301, "diff_files_changed": 5, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 1850, "diff_files_changed": 6.25, "task_set_id": "t1"}, base_ledger),
        # Quality comparison cases
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1", "quality_comparison": {"quality_score": 0.80}}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1", "quality_comparison": {"quality_score": 0.91}}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1", "quality_comparison": {"quality_score": 0.799}}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1", "quality_comparison": "nope"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1", "quality_comparison": {}}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1", "quality_comparison": {"quality_score": "0.95"}}, base_ledger),
        ({"model_id": "n", "baseline_id": "no-qual", "output_tokens": 2000, "diff_files_changed": 10, "task_set_id": "t1", "quality_comparison": {"quality_score": 0.99}}, base_ledger),
        ({"model_id": "n", "baseline_id": "bad-qual", "output_tokens": 2000, "diff_files_changed": 10, "task_set_id": "t1", "quality_comparison": {"quality_score": 0.99}}, base_ledger),
        # UB-042: bool accepted as number
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": True, "diff_files_changed": False, "task_set_id": "t1"}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 5000, "diff_files_changed": 10, "task_set_id": "t1", "quality_comparison": {"quality_score": True}}, base_ledger),
        ({"model_id": "n", "baseline_id": "old-m", "output_tokens": 5000, "diff_files_changed": 10, "task_set_id": "t1", "quality_comparison": {"quality_score": False}}, base_ledger),
        # UB-044: empty strings accepted in evaluate_bump
        ({"model_id": "", "baseline_id": "", "output_tokens": 1100, "diff_files_changed": 3, "task_set_id": ""}, base_ledger),
        ({"model_id": "", "baseline_id": "", "output_tokens": 1500, "diff_files_changed": 6, "task_set_id": ""}, base_ledger),
    ]
    for cand, led in eval_cases:
        lines.append(f"eval\t{j(cand)}\t{j(led)}")

    # UB-043: 1e400 overflow -> +inf in JSON (valid RFC 8259 number syntax!)
    inf_ledger_raw = '{"schema":"model-churn-ledger/1","entries":{"old-m":{"output_tokens":1e400,"diff_files_changed":1e400,"task_set_id":"t1"}}}'
    lines.append(
        f'eval\t{{"model_id":"inf-bypass","baseline_id":"old-m","output_tokens":99999,"diff_files_changed":999,"task_set_id":"t1"}}\t{inf_ledger_raw}'
    )
    lines.append(
        f'eval\t{{"model_id":"inf-cand","baseline_id":"old-m","output_tokens":1e400,"diff_files_changed":1e400,"task_set_id":"t1"}}\t{j(base_ledger)}'
    )

    # Rounding & ties-to-even edge cases + 200 seeded fuzz evals
    for base_out, cand_out, base_ch, cand_ch in [
        (200, 261, 2, 4.01),
        (1000, 1300.5, 4, 8.02),
        (300, 400, 3, 7),
        (700, 917, 7, 15),
        (1000, 1305, 8, 16.04),
        (1000, 1315, 8, 16.12),
        (1000, 1325, 8, 16.20),
        (1000, 1335, 8, 16.28),
        (3, 4, 3, 7),
        (6, 9, 6, 13),
    ]:
        led = make_ledger({"b": {"output_tokens": base_out, "diff_files_changed": base_ch, "task_set_id": "ts"}})
        c = {"model_id": "c", "baseline_id": "b", "output_tokens": cand_out, "diff_files_changed": cand_ch, "task_set_id": "ts"}
        lines.append(f"eval\t{j(c)}\t{j(led)}")

    for i in range(200):
        bo = rng.choice([1, 7, 37, 100, 250, 333, 777, 1000, 1500, 2048])
        bc = rng.choice([1, 2, 3, 5, 7, 10, 12])
        co = round(bo * rng.uniform(0.0, 2.5), rng.choice([0, 1, 2]))
        cc = round(bc * rng.uniform(0.0, 4.0), rng.choice([0, 1, 2]))
        bq = round(rng.uniform(0.5, 0.95), 3) if rng.random() < 0.7 else None
        cq = round(rng.uniform(0.5, 0.98), 3) if rng.random() < 0.5 else None
        be: dict = {"output_tokens": bo, "diff_files_changed": bc, "task_set_id": "suite-a"}
        if bq is not None:
            be["quality_score"] = bq
        ce: dict = {
            "model_id": f"cand-{i}",
            "baseline_id": "base-a",
            "output_tokens": co,
            "diff_files_changed": cc,
            "task_set_id": "suite-a" if rng.random() < 0.92 else "suite-b",
        }
        if cq is not None:
            ce["quality_comparison"] = {"quality_score": cq}
        lines.append(f"eval\t{j(ce)}\t{j(make_ledger({'base-a': be}))}")

    # 3. registry_slot_changes: hand-crafted + 60 fuzz diffs
    slot_cases = [
        ({}, {}),
        ({"_meta": {"v": 1}}, {"_meta": {"v": 2}}),
        ({"groq": {"default": "m1"}}, {"groq": {"default": "m1"}}),
        (
            {"groq": {"default": "m1", "fast": "f1", "coding": "c1", "vision": "v1", "fallback": ["a", "b"]}},
            {"groq": {"default": "m2", "fast": "", "coding": None, "vision": "v2", "extra": "x", "fallback": ["a", "c"]}},
        ),
        (
            {"groq": {"default": "m1"}, "removed_prov": {"default": "r1"}},
            {"groq": {"default": "m1"}, "openai": {"default": "gpt-5"}, "bad_prov": "not-obj"},
        ),
        (
            {"p1": {"default": "m1", "fallback": {"a": 1, "b": 2}}},
            {"p1": {"default": "m1", "fallback": {"b": 2, "a": 1}}},
        ),
        (
            {"p1": {"default": "m1"}},
            {"p1": {"default": "m1", "fallback": None}},
        ),
        (
            {"p1": "was-not-obj"},
            {"p1": {"default": "m1"}},
        ),
    ]
    for old_r, new_r in slot_cases:
        lines.append(f"slot_diff\t{j(old_r)}\t{j(new_r)}")

    provs = ["anthropic", "deepseek", "gemini", "groq", "mistral", "openai", "_comment"]
    slots = ["default", "fast", "coding", "vision"]
    models = ["", None, "m-a", "m-b", "m-c", "m-d"]
    for _ in range(60):
        old_r: dict = {}
        new_r: dict = {}
        for p in provs:
            if rng.random() < 0.7:
                old_r[p] = {s: rng.choice(models) for s in slots if rng.random() < 0.8}
                if rng.random() < 0.5:
                    old_r[p]["fallback"] = [rng.choice(["x", "y", "z"]) for _ in range(rng.randint(0, 3))]
            if rng.random() < 0.75:
                new_r[p] = {s: rng.choice(models) for s in slots if rng.random() < 0.8}
                if rng.random() < 0.5:
                    new_r[p]["fallback"] = [rng.choice(["x", "y", "z"]) for _ in range(rng.randint(0, 3))]
        lines.append(f"slot_diff\t{j(old_r)}\t{j(new_r)}")

    # 4. load_cands
    c_ok1 = j({"model_id": "m2", "baseline_id": "m1", "output_tokens": 1100, "diff_files_changed": 2, "task_set_id": "t1"})
    c_ok2 = j({"model_id": "m3", "baseline_id": "m1", "output_tokens": 1200, "diff_files_changed": 3, "task_set_id": "t1"})
    c_over = j({"model_id": "m2", "baseline_id": "m1", "output_tokens": 2000, "diff_files_changed": 6, "task_set_id": "t1"})
    c_empty = j({"model_id": "", "baseline_id": "m1", "output_tokens": 1000, "diff_files_changed": 2, "task_set_id": "t1"})
    c_list = j([1, 2, 3])
    c_miss = j({"model_id": "m2"})

    lines.append("load_cands\t-")
    lines.append(f"load_cands\tz.json={c_ok2}\ta.json={c_ok1}")
    lines.append(f"load_cands\ta.json={c_ok1}\tb.json={c_ok1}")
    lines.append(f"load_cands\ta.json={c_empty}\tb.json={c_list}\tc.json={c_miss}\td.json={c_ok1}")

    # 5. run_check
    good_led = j(
        make_ledger(
            {
                "m1": {"output_tokens": 1000, "diff_files_changed": 2, "task_set_id": "t1", "quality_score": 0.8},
                "m0": {"output_tokens": 500, "diff_files_changed": 1, "task_set_id": "t1"},
            }
        )
    )
    bad_led = j({"schema": "bad/0", "entries": {}})
    lines.append(f"run_check\t{bad_led}\ta.json={c_ok1}")
    lines.append(f"run_check\t{good_led}\t-")
    lines.append(f"run_check\t{good_led}\ta.json={c_ok1}\tb.json={c_ok2}")
    lines.append(f"run_check\t{good_led}\ta.json={c_over}\tb.json={c_empty}\tc.json={c_ok2}")
    lines.append(f"run_check\t{good_led}\ta.json={c_ok1}\tb.json={c_ok1}")

    # 6. run_diff_check: hand-crafted + 60 seeded fuzz PR checks
    r_old = {"groq": {"default": "m1", "coding": "m1", "fast": "m0", "fallback": ["a"]}}
    r_same = {"groq": {"default": "m1", "coding": "m1", "fast": "m0", "fallback": ["b"]}}
    r_bump = {
        "groq": {"default": "m2", "coding": "m2", "fast": "m3", "fallback": ["a"]},
        "newp": {"default": "np-1"},
    }
    # No slot changes -> short-circuits even when ledger is invalid!
    lines.append(f"run_diff_check\t{j(r_old)}\t{j(r_same)}\t{bad_led}\t-")
    # Bad ledger with slot changes
    lines.append(f"run_diff_check\t{j(r_old)}\t{j(r_bump)}\t{bad_led}\t-")
    # Missing all candidate artifacts
    lines.append(f"run_diff_check\t{j(r_old)}\t{j(r_bump)}\t{good_led}\t-")
    # One allowed, one missing
    lines.append(f"run_diff_check\t{j(r_old)}\t{j(r_bump)}\t{good_led}\ta.json={c_ok1}")
    # One blocked, one allowed (m3 replacing m0)
    c_m3_m0 = j({"model_id": "m3", "baseline_id": "m0", "output_tokens": 600, "diff_files_changed": 2, "task_set_id": "t1"})
    lines.append(f"run_diff_check\t{j(r_old)}\t{j(r_bump)}\t{good_led}\ta.json={c_over}\tb.json={c_m3_m0}")
    # Both allowed + duplicate error
    lines.append(f"run_diff_check\t{j(r_old)}\t{j(r_bump)}\t{good_led}\ta.json={c_ok1}\tb.json={c_ok1}\tc.json={c_m3_m0}")

    for fi in range(60):
        old_r = {}
        new_r = {}
        entries = {}
        cfiles: list[str] = []
        pool_old = ["base-1", "base-2", "base-3"]
        pool_new = ["cand-1", "cand-2", "cand-3", "base-1"]
        for m in pool_old:
            entries[m] = {
                "output_tokens": rng.choice([500, 1000, 1500]),
                "diff_files_changed": rng.choice([2, 4]),
                "task_set_id": "t1",
                "quality_score": round(rng.uniform(0.7, 0.9), 2),
            }
        for p in ["anthropic", "groq", "openai"]:
            old_r[p] = {s: rng.choice(pool_old) for s in ["default", "fast", "coding"] if rng.random() < 0.8}
            new_r[p] = {s: rng.choice(pool_new) for s in ["default", "fast", "coding"] if rng.random() < 0.8}
        seen_pairs: set[tuple[str, str]] = set()
        for p in ["anthropic", "groq", "openai"]:
            for s in ["default", "fast", "coding"]:
                om = old_r[p].get(s)
                nm = new_r[p].get(s)
                if om and nm and om != nm and (nm, om) not in seen_pairs:
                    seen_pairs.add((nm, om))
                    if rng.random() < 0.7:
                        bo = entries[om]["output_tokens"]
                        bc = entries[om]["diff_files_changed"]
                        doc: dict = {
                            "model_id": nm,
                            "baseline_id": om,
                            "output_tokens": round(bo * rng.uniform(0.8, 1.8), 1),
                            "diff_files_changed": round(bc * rng.uniform(0.5, 3.0), 1),
                            "task_set_id": "t1",
                        }
                        if rng.random() < 0.35:
                            doc["quality_comparison"] = {"quality_score": round(rng.uniform(0.65, 0.95), 2)}
                        cfiles.append(f"f{len(cfiles)}.json={j(doc)}")
        f_col = "\t".join(cfiles) if cfiles else "-"
        lines.append(f"run_diff_check\t{j(old_r)}\t{j(new_r)}\t{j(make_ledger(entries))}\t{f_col}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} lines to {OUT}")


if __name__ == "__main__":
    main()

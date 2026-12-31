#!/usr/bin/env python3
"""Reference side of the dual_pool_priority_router parity harness (upstream module, unchanged).

Script lines: see dual_pool_priority_router_harness.blood.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from gateway_pkg import dual_pool_priority_router as dpr  # noqa: E402  (upstream, unchanged)


def split_csv(s: str) -> list[str]:
    if s == "-" or not s:
        return []
    return s.split(",")


def parse_env_pairs(f: list[str], start: int) -> dict[str, str]:
    env: dict[str, str] = {}
    for raw in f[start:]:
        kv = raw.split("=")
        k = kv[0] if len(kv) > 0 else ""
        v = kv[1] if len(kv) > 1 else ""
        env[k] = v
    return env


def parse_custom_model(raw: str) -> dpr.PoolModelEntry:
    p = raw.split("|")
    keys: list[dpr.KeySlot] = []
    if len(p) > 7 and p[7] != "-" and p[7]:
        for kp in p[7].split(","):
            ae = kp.split(":")
            alias = ae[0] if len(ae) > 0 else ""
            env_k = ae[1] if len(ae) > 1 else alias
            keys.append(dpr.KeySlot(alias=alias, env_key=env_k))
    return dpr.PoolModelEntry(
        model_id=p[0],
        provider=p[1],
        pool=p[2],
        capabilities=tuple(split_csv(p[3])),
        active_model_name=p[4],
        latency_ms=float(p[5]),
        status=p[6],
        reason="Initialized",
        keys=keys,
    )


def fmt_slots(slots: list[dpr.KeySlot]) -> str:
    if not slots:
        return "-"
    return ",".join(f"{s.alias}:{s.env_key}" for s in slots)


def parse_probe_outcome(raw: str) -> tuple[bool, float, int, str | None]:
    p = raw.split(",")
    ok = p[0] == "1"
    lat = float(p[1])
    code = int(p[2])
    disc: str | None = None
    if len(p) > 3 and p[3] != "-":
        disc = "" if p[3] == "empty" else p[3]
    return (ok, lat, code, disc)


def main() -> int:
    text = sys.stdin.buffer.read().decode("utf-8")
    clock_box = [0.0]
    clock = lambda: clock_box[0]  # noqa: E731

    saved_env = dict(os.environ)
    try:
        os.environ.clear()
        router = dpr.DualPoolPriorityRouter(models=None, clock=clock, max_events=50)
    finally:
        os.environ.clear()
        os.environ.update(saved_env)

    out: list[str] = []
    for line in text.split("\n"):
        if not line:
            continue
        f = line.split("\t")
        op = f[0]
        if op == "init_env":
            clock_box[0] = float(f[1])
            max_ev = int(f[2])
            env = parse_env_pairs(f, 3)
            saved = dict(os.environ)
            try:
                os.environ.clear()
                os.environ.update(env)
                router = dpr.DualPoolPriorityRouter(models=None, clock=clock, max_events=max_ev)
            finally:
                os.environ.clear()
                os.environ.update(saved)
            out.append(f"ok {len(router._models)}")
        elif op == "init_custom":
            clock_box[0] = float(f[1])
            max_ev = int(f[2])
            models = [parse_custom_model(raw) for raw in f[3:]]
            router = dpr.DualPoolPriorityRouter(models=models, clock=clock, max_events=max_ev)
            out.append(f"ok {len(router._models)}")
        elif op == "scan":
            prefixes = tuple(split_csv(f[1]))
            env = parse_env_pairs(f, 2)
            out.append(fmt_slots(dpr.DualPoolPriorityRouter._scan_keys(prefixes, env)))
        elif op == "scan_web":
            bundles = tuple(split_csv(f[1]))
            indivs = tuple(split_csv(f[2]))
            env = parse_env_pairs(f, 3)
            out.append(fmt_slots(dpr.DualPoolPriorityRouter._scan_web_keys(bundles, indivs, env)))
        elif op == "select":
            clock_box[0] = float(f[1])
            res = router.select_best_model(f[2])
            if res is None:
                out.append("none")
            else:
                m, s = res
                out.append(f"{m.model_id} {s.alias} {m.active_model_name} {m.status}")
        elif op == "report":
            clock_box[0] = float(f[1])
            router.report_outcome(f[2], f[3], f[4] == "1", float(f[5]), int(f[6]))
            out.append("ok")
        elif op == "recheck":
            clock_box[0] = float(f[1])
            table: dict[str, tuple[bool, float, int, str | None]] = {}
            for raw in f[2:]:
                kv = raw.split("=")
                if len(kv) >= 2:
                    table[kv[0]] = parse_probe_outcome(kv[1])
            probed: list[str] = []

            def probe(m: dpr.PoolModelEntry, k: dpr.KeySlot):
                probed.append(f"{m.model_id}:{k.alias}")
                return table.get(m.model_id, (True, 500.0, 200, None))

            router.run_background_recheck(probe)
            out.append("probed=" + (",".join(probed) if probed else "-"))
        elif op == "telemetry":
            clock_box[0] = float(f[1])
            snap = router.get_live_telemetry()
            pl = ";".join(
                f"#{r['rank']}:{r['model_id']}:{r['status']}:{r['latency_ms']:.1f}:{r['active_model']}:{r['reason']}"
                for r in snap["priority_list"]
            )
            kh = ";".join(
                f"{mid}:{d['total_keys']}/{d['healthy_keys']}/{d['cooldown_keys']}"
                for mid, d in snap["key_pool_health"].items()
            )
            ev = ";".join(f"{e['ts']:.1f}:{e['message']}" for e in snap["recent_events"])
            out.append(f"pl=[{pl}] kh=[{kh}] ev=[{ev}]")
        else:
            out.append("err")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

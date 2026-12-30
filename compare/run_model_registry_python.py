#!/usr/bin/env python3
"""Reference side of the model_registry parity harness (upstream model_registry.py, unchanged).

The runtime JSON override and the env path are replaced by explicit script input, so both sides
see the same data. The upstream module itself is not edited; only `_load_json_override` is swapped.

Script lines (one output line each; any exception prints `err`):
  reset                     -> `reset` (clears all override entries)
  override PROV CAT VAL     -> `override` (adds a JSON-override entry; `-` = empty; fallback VAL is comma-split)
  build                     -> `ok` / `err`            (get_registry() with the current override)
  resolve PROV CAT          -> model id / `err`
  chain PROV                -> comma-joined fallback chain / `err`
  list PROV|-               -> comma-joined `prov:cat=model` (fallback: one entry per item) / `err`
  env KEY VAL               -> `env` (sets os.environ; `-` = empty)
  envres KEY PROV CAT       -> resolve_model_from_env / `err`
`-` in the list op means all providers. An empty list prints `-`.
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference", "python"))

from gateway_pkg import model_registry as mr  # noqa: E402  (upstream, unchanged)

OVERRIDE: dict = {}


def _override_from_state():
    return copy.deepcopy(OVERRIDE)


mr._load_json_override = _override_from_state  # the only change: no file / env read


def value_of(cat: str, raw: str):
    if cat == "fallback":
        return [] if raw == "-" else raw.split(",")
    return "" if raw == "-" else raw


def joined(xs) -> str:
    return ",".join(xs) if xs else "-"


def main() -> int:
    out: list[str] = []
    for raw_line in sys.stdin.read().split("\n"):
        if not raw_line:
            continue
        f = raw_line.split(" ")
        try:
            if f[0] == "reset":
                OVERRIDE.clear()
                mr.invalidate_registry()
                out.append("reset")
            elif f[0] == "override":
                OVERRIDE.setdefault(f[1], {})[f[2]] = value_of(f[2], f[3])
                mr.invalidate_registry()
                out.append("override")
            elif f[0] == "build":
                mr.invalidate_registry()
                mr.get_registry()
                out.append("ok")
            elif f[0] == "resolve":
                out.append(mr.resolve_model(f[1], f[2]))
            elif f[0] == "chain":
                out.append(joined(mr.get_fallback_chain(f[1])))
            elif f[0] == "list":
                prov = None if f[1] == "-" else f[1]
                entries = []
                for e in mr.list_models(prov):
                    entries.append(f"{e.provider}:{e.category}={e.model}")
                out.append(joined(entries))
            elif f[0] == "env":
                os.environ[f[1]] = "" if f[2] == "-" else f[2]
                out.append("env")
            elif f[0] == "envres":
                out.append(mr.resolve_model_from_env(f[1], f[2], f[3]))
            else:
                out.append("err")
        except Exception:
            out.append("err")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

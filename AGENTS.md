# AGENTS.md — supremeai-blood

## Purpose
This repository is an independent rebuild of [Supremeai-bd/supremeai](https://github.com/Supremeai-bd/supremeai) in the [Blood](https://github.com/anomalyco/blood) language.

## Core Workflow (Keep It Simple)
1. **Rebuild independently:** Pick a module from `Supremeai-bd/supremeai`, port it to Blood cleanly, and verify with `blood check`, `blood lint`, `blood test`, and differential parity (`compare/`) against the vendored Python snapshot in `reference/python/`.
2. **Never block on upstream:** `supremeai-blood` moves forward at its own pace. Do not wait for changes in `Supremeai-bd/supremeai`.
3. **Log upstream bugs separately:** Whenever rebuilding, property-testing, or parity-checking reveals a real bug, edge case, or logic flaw in `Supremeai-bd/supremeai`, record it in [`UPSTREAM_BUGS.md`](./UPSTREAM_BUGS.md) with:
   - Upstream file path + commit SHA
   - Exact bug description & minimal repro input
   - Status (`open` / `fixed-upstream`)
4. **Clean Blood first:** Keep `supremeai-blood` clean, idiomatic, and well-tested so it can serve as both a verification lab today and a future production candidate when Blood matures.

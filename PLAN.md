# Plan: supremeai → Blood port (two-agent split)

Branch: `arena/0d9bbf4e-supremeai-blood` (PR #1 → `main`). Upstream pinned at `9d5065c`.
Rules for both agents: port = upstream behaviour (no fixes in `*.blood`); bugs go to `UPSTREAM_BUGS.md`;
every module ships with `<name>.blood`, `<name>_harness.blood`, `<name>_tests.blood`, a `compare/run_<name>_python.py`
driver, a corpus generator in `compare/`, and a row in README. CI (`blood-parity`) must be green before merge.

## Progress
- Agent A: `run_parity.sh` split done (`parity_core.sh` / `parity_gateway.sh`); `mcp_audit` pure part done (UB-014 recorded).
- Agent A: `text_helpers` supplementary-plane escapes fixed (`\UHHHHHHHH`, both sides). `tower_authz` confirmed green.
- Agent A: M3: `governance` (UB-015, UB-016), `intent_parser` rule part (UB-017, UB-019), `mcp_client` pure parts (UB-018) green. M3 remaining: none in the list; next is M4/M5 in coordination with Agent B.

- Agent A (after M3, order chosen by value): `adaptive_engine/capability_registry` lifecycle core green (in-memory store; `list`, `record_usage` and `search_for_requirement` ported with float metrics in thousandths, pending CI; JSON fields still to port; UB-020, UB-021, UB-157, UB-158). `mcp_skeleton` resource-backed `list_resources`, `get_resource`, `get_kaggle_quota` (PR #33 merged) deployment-backed `get_deployment` (PR #35 merged), and task-backed `get_task_status` (pending CI) added (real in-memory resource registry in the driver; pending CI). `mcp_skeleton` dispatch core green; registry-backed `get_capabilities`, `find_capability`, `detect_capability_gap` ported (pending CI; other OBSERVE/ANALYZE handlers still to port, they need resource, deployment, health and task state) (categories, manifest, ACT path raises TypeError per UB-016, pure analyze handlers). Its OBSERVE/ANALYZE handlers need resource, deployment, health and task ports first.
- Agent A: `resource_registry` pure part green (in-memory CRUD with SQL-equivalent results, adapter table, `control()` over stub adapter kinds; UB-024, UB-025 probe-confirmed). Schema and JSON columns out of slice.
- Agent A: `learning_loop` pure part (stage vocabulary, signals and opportunities in memory, `advance_stage` validation, list filters; UB-080..UB-083 probe-confirmed). SQLite schema, evidence JSON, uuid/datetime defaults and the EWC float stub out of slice. Blood port pending CI.
- Agent A: `approval_workflow` pure part green (proposal dedup and cooldown, decide with expiry check, execute, pending and decision lists, `requires_approval`; 1471-op corpus; UB-026..029 probe-confirmed). SQLite schema and JSON columns out of slice.
- Agent A: adaptive_engine `registry` (PlatformRegistry, ten preloaded platforms, dict-order semantics) green: 704 ops. `platform_learner` pure part ported (fallback profile, fence stripping, 15k clip, prompt; 364-op corpus). JSON parse, Firestore save and `api_endpoints` out of slice. `deployment_tracker` in-memory core ported (722 ops; UB-129..131). `task_engine` in-memory core ported (848 ops; UB-132..135). `source_governance` in-memory core ported (935 ops; UB-136..138). `experience_db` SQLite store ported (400 ops; UB-139..140; vector side out of slice). Next: the remaining pure adaptive_engine modules in PLAN order.
- Agent A: adaptive_engine `capability_node` (bridge) and `governed_executor` green (909 ops; real in-memory SQLite registry; `record_usage` traced, metric math pending the float-metrics port; UB-090 probe-confirmed). `_store` is SQLite infrastructure, out of slice.
- Agent A: utils slice closed: `branding`, `api_tracker`, `timestamps`, `time_utils`, `http_client.handle_api_error` green. Out of slice: `uuid_gen` (UUIDv7 algorithm is in the external `uuid6` package; fallback is `uuid4`, so there is no upstream logic to port), `lazy_loader` (import machinery and logging), `firestore_helpers` and `background_tasks` (Firestore client and asyncio tasks, I/O).
- Agent A: `health_model` pure part (normaliser, severity, composite, consumers, regression): Blood port pending CI; SQL aggregator and `record()` are out of slice. UB-022 probe-confirmed, UB-023 code-reading.
- Agent B: M2 `memory_gate` (1,295 ops, UB-030..UB-033), M4 `dual_pool_priority_router` (693 ops, UB-034..UB-037) / `provider_chain` (606 ops, UB-038..UB-041) / `model_churn_gate` (422 ops, UB-042..UB-045), M5 `gateway_config` (453 ops, UB-046..UB-049), M6 `memory` (466 ops, UB-050..UB-053), M7 `user_memory_engine` (357 ops, UB-054..UB-057), M8 `memory_store` (336 real-SQLite ops, UB-058..UB-061), M9 `gateway_main` (`apps/gateway/main.py`, 388 ops, UB-062..UB-066), and M10 `gateway_service_app` (`apps/gateway/service/{app,status_publication,release_info,cors_guard,auth_verification}.py`, 443 ops, UB-067..UB-071) all green in CI (merged via PR #7). Phase B1 (remaining top-level `apps/gateway/*.py`): M11 `tool_pruner` (407 ops, UB-072..UB-074), M12 `metrics_exporter` (347 ops, UB-075..UB-078), M13 `stealth_webhook` (130 ops, UB-079, UB-100..UB-101), plus `apps/gateway/admin_auth.py` audited as a pure 34-symbol re-export shim from `gateway.service.admin_auth` (no standalone port needed). Next: Phase B2 pure `apps/gateway/service/` modules. Remaining out-of-scope I/O & crypto modules (`service/storage`, `service/admin_auth`, `service/sync_hub`, `service/pool`, passkey/auth crypto) stay deferred until a Blood crypto package is chosen.

## Done (on this branch)
- circuit_breaker, sanitization, rate_limit (+ fixed variants), mcp_policy (+ generated tool table), mcp_allowlist,
  model_horizon (+ generated data), model_registry (+ generated data), text_helpers, json_helpers,
  adaptive_engine/correlation, mcp_runtime/tower_authz, gateway/dynamic_llm_router (tombstone).

## Ownership (to avoid merge conflicts)

### Agent A — core side (`apps/core/...`, `apps/gateway/service/...` not included)
Files it may touch: `mcp_*.blood`, `correlation*`, `json_helpers*`, `text_helpers*`, `tower_authz*`, new `core_*` modules.
1. `mcp_runtime/mcp_audit` — injected clock (u64 ms), id generator, sinks (file/supabase/chain) as explicit values.
   Float `latency_ms` → fixed-point `u64` microseconds (decided with the corpus; document rounding vs Python `round(x, 2)`).
2. `mcp_runtime/mcp_client` (277 lines) — process/transport stubbed; port only the pure request/response shaping.
3. `adaptive_engine/*` pure modules: `intent_parser` (281), `governance` (288), `health_model` (303),
   `resource_registry` (390), `capability_registry` (562), `approval_workflow` (472), `mcp_skeleton` (378), `learning_loop` (386).
   Order: smallest first; each one is a separate PR-sized commit.
4. `utils/*` remaining files. Fixed variants stay as `fixed_*.blood` next to their ports.

### Agent B — gateway side (`apps/gateway/...`)
Files it may touch: `gateway_*`, `memory*`, `provider*`, `model_churn*`, `dual_pool*`, `config*`, new `gateway_*` modules.
1. `memory_gate` (102) — cosine/tf-idf with fixed-point; needs `ln`/`sqrt` implemented in Blood (std has none).
   Decision rule: compare decisions on the corpus; any score-threshold disagreement is listed in UPSTREAM_BUGS or a fixed-point note.
2. `dual_pool_priority_router` (359), `provider_chain` (469), `model_churn_gate` (417).
3. `config` (534): env parsing as explicit map input; no `os.environ` reads.
4. `memory` (275) → `memory_store` (769) → `user_memory_engine` (623), I/O stays outside.
5. `main.py` (1650) and `service/app.py` (1657) are LAST: split into pure route-decision functions; HTTP stays out of scope.

### Not owned by either yet (decide later, both agents see this)
`service/storage` (1186), `service/admin_auth` (1351), `service/sync_hub`, `service/pool`, passkeys/auth: mostly I/O and crypto.
Plan: port pure decision logic only; crypto primitives stay as a documented gap until a Blood crypto package is chosen.

## Shared files — coordination
- `compare/run_parity.sh`: **Agent A** first splits it: `run_parity.sh` sources `compare/parity_core.sh` (A) and
  `compare/parity_gateway.sh` (B). After that each agent edits only its own file.
- `README.md` table: each agent appends only its own rows; rebase before push.
- `UPSTREAM_BUGS.md`: append-only rows; UB numbers reserved: A → UB-014..UB-029 (full) and UB-080..UB-099 (`learning_loop` onward); B → UB-030..UB-079 (M2–M13) and UB-100..UB-149 (B1/B2 onward).
- `.github/workflows/blood.yml`: nobody edits it without telling the other agent.
- `main` branch rules: both agents work on the PR branch only; `git pull --rebase` before each push.

## Milestones
- M1 (A): split `run_parity.sh`; `mcp_audit` pure part green.
- M2 (B): `memory_gate` green with fixed-point ln/sqrt.
- M3 (A): `mcp_client`, `intent_parser`, `governance` green.
- M4 (B): `dual_pool_priority_router`, `provider_chain`, `model_churn_gate` green.
- M5 (both): `config`, `memory*`; then `main.py` route-decision split.
- M11–M13 (B, Phase B1): `tool_pruner`, `metrics_exporter`, `stealth_webhook` green (`0d8b5d3`, CI `52943249219`, 884 ops; `admin_auth.py` documented as re-export shim).
- M14–M16 (B, Phase B2 Batch 1): `service/trivial_input`, `service/response_guard`, `service/free_route_policy` green (`34bb429`, CI `52945495309`, 346 ops, UB-102..UB-106, native `std.crypto.hmac_sha256`).
- M17–M20 (B, Phase B2 Batch 2): `service/stream_sanitizer`, `service/tool_schema_gate`, `service/adaptive_routing`, `service/route_arbiter` green (`2ee4419`, CI `52947314361`, 282 ops, UB-107..UB-112 incl. P0 `boolean` crash UB-109).
- Each milestone: CI green on the branch, README rows updated, PR comment with the corpus counts.

## Risks
- Blood v0.0.28 has no `log`, `sqrt`, bit ops, `as`, or `Char` arithmetic: use integer/fixed-point and document it.
- CI is the only Blood compiler: each push costs ~2–4 minutes; batch small fixes.
- Float rounding differences show up only in corpora; every such module must state its precision in its header.

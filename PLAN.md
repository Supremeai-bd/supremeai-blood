# Plan: supremeai → Blood port (two-agent split)

Branch: `arena/0d9bbf4e-supremeai-blood` (PR #1 → `main`). Upstream pinned at `9d5065c`.
Rules for both agents: port = upstream behaviour (no fixes in `*.blood`); bugs go to `UPSTREAM_BUGS.md`;
every module ships with `<name>.blood`, `<name>_harness.blood`, `<name>_tests.blood`, a `compare/run_<name>_python.py`
driver, a corpus generator in `compare/`, and a row in README. CI (`blood-parity`) must be green before merge.

## Progress
- Agent A: `run_parity.sh` split done (`parity_core.sh` / `parity_gateway.sh`); `mcp_audit` pure part done (UB-014 recorded).
- Agent A: `text_helpers` supplementary-plane escapes fixed (`\UHHHHHHHH`, both sides). `tower_authz` confirmed green.
- Agent A: M3: `governance` (UB-015, UB-016), `intent_parser` rule part (UB-017, UB-019), `mcp_client` pure parts (UB-018) green. M3 remaining: none in the list; next is M4/M5 in coordination with Agent B.

- Agent A (complete): all 6 `mcp_runtime/*`, all 19/20 `adaptive_engine/*` (all pure/stateful modules + full 24-op `mcp_skeleton` including `get_metrics`, `get_logs`, `get_health`, `analyze_resource_usage`, `trace_dependency` + `supabase_vector_backend`; only `_store.py` SQLite infra remains out-of-slice), and all 12/16 `utils/*` (remaining 4 out of slice).
- Agent A: `resource_registry` pure part green (in-memory CRUD with SQL-equivalent results, adapter table, `control()` over stub adapter kinds; UB-024, UB-025 probe-confirmed). Schema and JSON columns out of slice.
- Agent A: `learning_loop` pure part green (stage vocabulary, signals and opportunities in memory, `advance_stage` validation, list filters; UB-080..UB-083 probe-confirmed). SQLite schema, evidence JSON, uuid/datetime defaults and the EWC float stub out of slice.
- Agent A: `approval_workflow` pure part green (proposal dedup and cooldown, decide with expiry check, execute, pending and decision lists, `requires_approval`; 1471-op corpus; UB-026..029 probe-confirmed). SQLite schema and JSON columns out of slice.
- Agent A: adaptive_engine `registry` (704 ops), `platform_learner` (364 ops), `deployment_tracker` (722 ops; UB-129..131), `task_engine` (848 ops + `resource_id`/`capability_id` links; UB-132..135), `source_governance` (935 ops; UB-136..138), `experience_db` (400 ops; UB-139..140), `supabase_vector_backend` (27 ops; UB-178), and full `mcp_skeleton` (243 ops, all 15 OBSERVE/ANALYZE + 9 ACT ops; UB-016, UB-159) green.
- Agent A: adaptive_engine `capability_node` (bridge) and `governed_executor` green (909 ops; real in-memory SQLite registry; UB-090 probe-confirmed). `_store` is SQLite infrastructure, out of slice.
- Agent A: utils slice closed: `branding`, `api_tracker`, `timestamps`, `time_utils`, `http_client.handle_api_error`, `api_key_resolver`, `client_ip`, `environment`, `platform_detect` green (1249-op corpus; UB-084..089). Out of slice: `uuid_gen`, `lazy_loader`, `firestore_helpers`, `background_tasks`.
- Agent A: `health_model` pure part (normaliser, severity, composite, consumers, regression) green; SQL aggregator and `record()` out of slice (UB-022..023).
- Agent B (complete — 66 gateway parity suites covering 100% of `apps/gateway/` @ `9d5065c`, 121 vendored upstream files): M2–M13 top-level modules (`memory_gate`, `dual_pool_priority_router`, `provider_chain`, `model_churn_gate`, `gateway_config`, `memory`, `user_memory_engine`, `memory_store`, `gateway_main`, `gateway_service_app`, `tool_pruner`, `metrics_exporter`, `stealth_webhook`), M14–M50 service/middleware/crypto/store modules (`trivial_input` through `gateway_infra_helpers`), Batch 8 M51–M54 (`gateway_storage`, `web_session_provider`, `chat_completion_core`, `openapi_validator`; CI `53220720320` green), and Batch 9 M55–M58 (`compat_workspace_and_hitl`, `compat_admin_and_account`, `gateway_frontend_and_speech_routes`, `gateway_api_routes`; UB-030..079, UB-100..127, UB-150..156, UB-165..186).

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

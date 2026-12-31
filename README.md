# supremeai-blood

A test project that re-implements parts of the Python gateway
([Supremeai-bd/supremeai](https://github.com/Supremeai-bd/supremeai), `apps/gateway`) in the
[Blood](https://github.com/anomalyco/blood) language, so the two versions can be compared
on identical inputs.

## Status

| Unit | Python source (supremeai @ 9d5065c) | Blood port | Parity |
|---|---|---|---|
| Circuit breaker | `apps/gateway/circuit_breaker.py` | `circuit_breaker.blood` | CI green: `blood check`, `lint`, `test`, and 7,505-op corpus diff identical |
| Sanitization | `apps/gateway/sanitization.py` | `sanitization.blood` | CI green: check, lint, unit tests, 5,205-op corpus diff identical |
| Rate limit (in-memory) | `apps/gateway/rate_limit.py` | `rate_limit.blood` | CI green: check, lint, unit tests, 7,209-op corpus diff identical (`compare/run_rate_python.py`) |
| MCP policy (R0–R6, dynamic overlay, DB-free) | `apps/core/mcp_runtime/mcp_policy.py` | `mcp_policy.blood`, `mcp_policy_tools.blood` (generated) | CI green: check, lint, unit tests, 3,124-op corpus diff identical (`compare/run_mcp_policy_python.py`). Upstream drift UB-012/013 kept as-is |
| MCP allowlist (server table, tool checks) | `apps/core/mcp_runtime/mcp_allowlist.py` | `mcp_allowlist.blood` | CI green: check, lint, unit tests, 1,520-op corpus diff identical (`compare/run_mcp_allowlist_python.py`). Env is an explicit argument |
| Model horizon (date drift intercept) | `apps/gateway/model_horizon.py` | `model_horizon.blood`, `model_horizon_data.blood` (generated from JSON) | CI green: check, lint, unit tests, 2,888-op corpus diff identical (`compare/run_model_horizon_python.py`). Dates `YYYY-MM-DD`, `as_of` explicit |
| Model registry (defaults, fail-closed validation, override) | `apps/gateway/model_registry.py` | `model_registry.blood`, `model_registry_data.blood` (generated, guarded against JSON drift) | CI green: check, lint, unit tests, 3,532-op corpus diff identical (`compare/run_model_registry_python.py`). JSON/env file read not ported; override passed explicitly |
| Text helpers (`strip_markdown_code_block`, Python `strip`/`splitlines` rules) | `apps/core/utils/text_helpers.py` | `text_helpers.blood` | CI green (parity): check, lint, unit tests, parity over every BMP code point plus generated markdown corpus (`compare/gen_text_helpers_corpus.py`, generated at run time, not committed) |
| Correlation IDs (context, child, headers) | `apps/core/adaptive_engine/correlation.py` | `correlation.blood` | CI green (parity): check, lint, unit tests, 913-op stateful corpus diff (`compare/run_correlation_python.py`). ContextVar becomes an explicit `Slot`; uuid injected; `extra` dict not ported (no caller sets it) |
| MCP audit (entry validation, to_dict JSON, flush threshold) | `apps/core/mcp_runtime/mcp_audit.py` (pure part) | `mcp_audit.blood` | CI green (parity): check, lint, unit tests, ~800-op stateful corpus (`compare/run_mcp_audit_python.py`). File/Supabase/chain sinks out of scope; uuid, time and server env injected; latency as centi-ms. UB-014 recorded |
| Tower tool authorization (tenant + category check) | `apps/core/mcp_runtime/tower_authz.py` | `tower_authz.blood` | CI green (parity): check, lint, unit tests, 521-op corpus diff (`compare/run_tower_authz_python.py`). DB loader replaced by an explicit tenant table; ASCII names only |
| Governance (risk classification, integer budgets, authorize decision; DB log out of scope) | `apps/core/adaptive_engine/governance.py` (pure part) | `governance.blood` | CI green (parity): check, lint, unit tests, 1,128-op stateful corpus (`compare/run_governance_python.py`). Budgets are i64 units; caller-supplied `risk_level` is honoured as in Python (UB-015) |
| Intent parser (keyword routing, one-shot clarify, ambiguity, extract_context; LLM call out of scope) | `apps/core/adaptive_engine/intent_parser.py` (rule part) | `intent_parser.blood` | CI green (parity): check, lint, unit tests, ~1,600-op stateful corpus (`compare/run_intent_parser_python.py`). Keyword matching is substring-based upstream: UB-017 (e.g. "improve" routes to reasoning) is ported as-is |
| MCP client (endpoint derivation, tag discovery + defaults; SDK I/O out of scope) | `apps/core/mcp_runtime/mcp_client.py` (pure parts) | `mcp_client.blood` | CI green (parity): check, lint, unit tests, 420-op corpus (`compare/run_mcp_client_python.py`). Endpoint derivation runs through the real upstream code with stubbed transports. UB-018 (SSE fallback never triggers) is code-reading |
| Dynamic LLM router (retired tombstone) | `apps/gateway/dynamic_llm_router.py` | `dynamic_llm_router.blood` | CI green (parity): both entry points fail, as Python raises; 4-op corpus |
| Capability registry, lifecycle core (states, transition table, register/dedup, promote, archive, delete; in-memory, JSON and float metrics out of this slice) | `apps/core/adaptive_engine/capability_registry.py` (lifecycle part) | `capability_registry.blood` | CI green (parity): check, lint, unit tests, 668-op corpus diff (`compare/run_capability_registry_python.py`). Covers all 144 (from, to) pairs, promote/archive/delete gating, dedup, invalid enum names. UB-020 (stale `archived_at` after reactivation) and UB-021 (no transaction) recorded |
| MCP skeleton, dispatch core (operation categories, manifest, unknown-op and ACT paths, pure `forecast_capability` / `correlate_error`; OBSERVE/ANALYZE registry handlers out of this slice) | `apps/core/adaptive_engine/mcp_skeleton.py` (dispatch part) | `mcp_skeleton.blood` | CI green (parity): check, lint, unit tests, 55-op corpus diff (`compare/run_mcp_skeleton_python.py`). Every ACT operation raises TypeError upstream (UB-016, probe-confirmed) and the port keeps it |
| Health model, pure part (status normaliser, severity, composite, top memory consumers, memory regression; SQL aggregator and `record()` out of slice) | `apps/core/adaptive_engine/health_model.py` (pure part) | `health_model.blood` | CI green (parity): check, lint, unit tests, 664-op corpus (`compare/run_health_model_python.py`). Memory is integer milli-MB; float-boundary cases in `compare/corpus/health_model_precision.txt` (not run). UB-022 probe-confirmed (ZeroDivisionError on zero baseline). |
| Resource registry, pure part (in-memory CRUD with SQL-equivalent results, adapter table, generic `control()` dispatch over stub adapter kinds; SQLite schema and JSON columns out of slice) | `apps/core/adaptive_engine/resource_registry.py` (pure part) | `resource_registry.blood` | CI green (parity): check, lint, unit tests, 730-op corpus (`compare/run_resource_registry_python.py`). UB-024 (duplicate id raises sqlite IntegrityError, `ResourceExistsError` unused) and UB-025 (negative limit returns all rows) probe-confirmed. |
| Approval workflow, pure part (proposal dedup and cooldown, decide with expiry check, execute, pending and decision lists, `requires_approval`; SQLite schema and JSON columns out of slice) | `apps/core/adaptive_engine/approval_workflow.py` (pure part) | `approval_workflow.blood` | CI green (parity): check, lint, unit tests, 1471-op corpus (`compare/run_approval_workflow_python.py`). UB-026 to UB-029 probe-confirmed. |
| Learning loop, pure part (evolution signals and learning opportunities in memory, stage vocabulary, `advance_stage` validation, list filters; SQLite schema, evidence JSON, uuid/datetime defaults and the EWC float stub out of slice) | `apps/core/adaptive_engine/learning_loop.py` (pure part) | `learning_loop.blood` | Parity green in CI (PR #11): 1635-op corpus (`compare/run_learning_loop_python.py`). UB-080 to UB-083 probe-confirmed. |
| utils: `api_key_resolver` (numbered keys, aliases, unified LLM route), `client_ip` (XFF, trusted hop count passed in) and `environment` (test/admin/autofix flags, Supabase and DB settings; `pytest` loaded and `core.config.settings` flags passed in) | `apps/core/utils/api_key_resolver.py`, `client_ip.py`, `environment.py` | `api_key_resolver.blood`, `client_ip.blood`, `environment.blood`, `utils_env.blood` (shared env table), `utils_harness.blood` | Parity pending CI: 1249-op corpus (`compare/run_utils_python.py`). `_trusted_proxy_count` and the `settings` flags are arguments in the port. UB-084 (whitespace-only `SUPABASE_SERVICE_ROLE_KEY` hides the legacy key) probe-confirmed. |
| JSON helpers (`json_error`, `json_success`, `json_response`; `json.dumps` output rules) | `apps/core/utils/json_helpers.py` | `json_helpers.blood` | CI green (parity): check, lint, unit tests, 1,300-op corpus diff (`compare/run_json_helpers_python.py`). Dict input becomes an ordered `JsonField` list with pre-encoded values |
| Memory gate (TF-IDF cosine relevance gating, leak rate) | `apps/gateway/memory_gate.py` | `memory_gate.blood` | CI green: check, lint, unit tests, 1,295-op corpus diff identical (`compare/run_memory_gate_python.py`). Uses Blood v0.0.28 IEEE-754 `f64`, `std.f64.ln`, `std.f64.sqrt`, Neumaier summation matching Python 3.12; `metadata` dict omitted; UB-030..UB-033 kept as-is |
| Dual-pool priority router (6-model ranking, key rotation, cooldowns, recheck, telemetry) | `apps/gateway/dual_pool_priority_router.py` | `dual_pool_priority_router.blood` | CI green: check, lint, unit tests, 693-op corpus diff identical (`compare/run_dual_pool_priority_router_python.py`). Env and clock explicit; optional `squad`/admin side effects omitted; UB-034..UB-037 kept as-is |
| Provider chain (failover ledger, URL/body normalization, credential/key pool, key rotation, fail-open circuit breaker) | `apps/gateway/provider_chain.py` | `provider_chain.blood` | CI green: check, lint, unit tests, 606-op corpus diff identical (`compare/run_provider_chain_python.py`). Async HTTP transport replaced by callbacks; env and `circuit_breaker.CircuitBreaker` explicit; UB-038..UB-041 kept as-is |
| Model churn gate (ledger validation, token/diff churn budget evaluation, quality non-regression override, registry slot diff, PR diff-check) | `apps/gateway/model_churn_gate.py` | `model_churn_gate.blood` | CI green: check, lint, unit tests, 422-op corpus diff identical (`compare/run_model_churn_gate_python.py`). Uses Blood v0.0.28 `std.json.Value`; filesystem and `git show` I/O replaced by explicit inputs; UB-042..UB-044 kept as-is, critical UB-045 (`_registry_at` absolute-path PR bypass) logged |
| Gateway config (fail-closed routing policy, 12-provider closed enum, credential-aware chain filtering, `ApiKeyRecord` + `key_type` catalog narrowing, `chain_for`) | `apps/gateway/config.py` | `gateway_config.blood` | CI green: check, lint, unit tests, 453-op corpus diff identical (`compare/run_gateway_config_python.py`). Uses Blood v0.0.28 `std.json.Value` and composes `provider_chain.{is_valid_secret,is_shared_pool_key_env}`; env and key-type catalog explicit; UB-046..UB-049 kept as-is |
| Memory sidecar (`MemoryStore` upsert/Jaccard search/clear/count + `QdrantMemoryStore` MD5 embed, UUIDv5 `point_id`, response parser) | `apps/gateway/memory.py` | `memory.blood` | CI green: check, lint, unit tests, 466-op corpus diff identical (`compare/run_memory_python.py`). Uses Blood v0.0.28 `std.crypto.{md5,Sha1}` and `std.json.Value`; HTTP/clock/random UUID stay outside; ASCII `\w+` tokenization; UB-050..UB-053 logged |
| User memory engine (multilingual Bengali/Banglish/English durable memory extractor, credential/injection sanitizer, UUIDv5 OID note slugs, Supabase response parser, collective AI briefing ranker) | `apps/gateway/service/user_memory_engine.py` | `user_memory_engine.blood` | CI green: check, lint, unit tests, 357-op multilingual corpus diff identical (`compare/run_user_memory_engine_python.py`). Uses Blood v0.0.28 `regex.PcreMatcher` (UTF-8 scalar mode), `std.crypto.Sha1`, `std.json.Value`; Supabase HTTP & caches stay outside; UB-054..UB-057 logged |
| Canonical memory store (3-tier conversations, ordered canonical messages, explicit-consent personal memory v1, durable user memories + cloud merge, provider attempts) | `apps/gateway/service/memory_store.py` | `memory_store.blood` | CI green: check, lint, unit tests, 336-op real-SQLite parity corpus diff identical (`compare/run_memory_store_python.py`). Composes `user_memory_engine.blood`; SQLite I/O, locks, clock, UUID4 & Supabase HTTP stay outside; UB-058..UB-061 logged |
| Gateway route decisions (limits, body-size gate, error envelope + ledger redaction, auth/scope/IP/rate-limit bucketing, CORS/metrics/health/models, SSE framing + stream relay failover, `/v1/chat/completions`, `/v1/memory/*`, `/v1/consensus`) | `apps/gateway/main.py` | `gateway_main.blood` | CI green: check, lint, unit tests, 388-op corpus diff identical (`compare/run_gateway_main_python.py`, pure-stdlib FastAPI/httpx shim executing unmodified `main.py`). Composes `sanitization.blood`, `gateway_config.blood`, `user_memory_engine.blood`; ASGI transport, sockets, clocks & Redis/Qdrant I/O stay outside; UB-062..UB-066 logged |
| Gateway service app decisions (CORS allowlist + strict `GatewayStrictCorsMiddleware`, `/metrics` gate, CWE-209 `_contract_detail`, stealth host masking & DNS detail, status publication & `/readyz`, `/release` identity, guest trial policy & `_env_admin_emails` & `_agent_tools_*`, 5-node fleet health aggregation, capability alias & V0 UI synthesis, client/guest/operator auth decisions) | `apps/gateway/service/{app,status_publication,release_info,cors_guard,auth_verification}.py` | `gateway_service_app.blood` | CI green: check, lint, unit tests, 443-op corpus diff identical (`compare/run_gateway_service_app_python.py`, pure-stdlib FastAPI/httpx shim executing all 5 unmodified upstream modules). Composes `user_memory_engine.blood`; ASGI transport, sockets, clocks, HMAC crypto & SQLite/HTTP I/O stay outside; UB-067..UB-071 logged |

Next: see [`PLAN.md`](PLAN.md) for the remaining work per agent (Agent A: `utils/*` and the leftover `adaptive_engine` modules; Agent B: gateway top-level and `service/` modules).
Upstream bugs found while porting are logged in [`UPSTREAM_BUGS.md`](UPSTREAM_BUGS.md).

**Rule:** ports stay identical to upstream (parity). Bugs are listed, not fixed, in the port. Fixed variants sit next to their port as `fixed_<name>.blood` (for example `fixed_rate_limit.blood`) and are compared against the same corpus. Only verified fixes go back to upstream.

## Layout

- `circuit_breaker.blood`, `sanitization.blood`: the Blood ports.
- `sanitization_harness.blood`, `sanitization_tests.blood`: harness and unit tests for sanitization.
- `reference/python/sanitization.py`: vendored upstream module, unchanged.
- `compare/gen_sanitization_corpus.py`, `compare/run_sanitization_python.py`: sanitization corpus and Python side.
- `circuit_breaker_tests.blood`: Blood unit tests (`blood test`).
- `harness.blood`: stdin/stdout driver for the Blood port.
- `reference/python/circuit_breaker.py`: vendored copy of the upstream Python module, unchanged.
- `compare/gen_corpus.py`: deterministic generator for the operation script.
- `compare/corpus/circuit_breaker.txt`: the generated script (7,505 operations, 5 configs).
- `compare/run_python.py`: runs the script through the Python reference.
- `compare/run_parity.sh`: runs every suite (both sides), diffs the outputs.
- `package.blood`: depends on `pkg/regex` (PCRE engine) for the sanitization regexes.
- `.github/workflows/blood.yml`: installs Blood v0.0.28 and runs check, lint, test and parity.

## Run it

```sh
blood check && blood lint && blood test
bash compare/run_parity.sh
```

Blood is not installable in the sandbox (release-asset hosts are blocked), so the Blood side is built and
verified on GitHub Actions (`.github/workflows/blood.yml`, Blood v0.0.28). Logs are kept as the `blood-logs` artifact.

## Semantic differences from the Python original

- `now` is an explicit `u64` argument (integer seconds), not a monotonic clock read. The harness
  drives both sides from the same timestamps.
- Parity covers integer clocks only. Python `float` seconds are not compared at fractional values.
- No lock: a breaker value has a single owner.
- Sanitization: regex runs fail-closed. If the regex engine exhausts its budget, `redact` returns the full mask and `looks_like_secret_value` returns `true`.
- Sanitization: ASCII semantics. `\b`, `\s` and lowercasing differ from Python's Unicode behaviour for non-ASCII text. The corpus is ASCII only.

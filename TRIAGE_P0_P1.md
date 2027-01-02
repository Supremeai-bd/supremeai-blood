# Upstream Bug Triage — P0 & P1 Action Plan (`UB-012` .. `UB-196`)

Authoritative triage of all **pending P0 (runtime crash / broken core invariant / data leak)** and **P1 (security / authz / policy / rate-limit bypass)** upstream bugs discovered while building the 101 Blood-vs-Python parity suites against `Supremeai-bd/supremeai` (pinned at `52f465297`, verified in sync against `main` @ `ed78a3ce03c5`).

Full details and reproducers for every bug (`UB-001`..`UB-196`) live in [`UPSTREAM_BUGS.md`](UPSTREAM_BUGS.md).

---

## Already Partially Fixed Upstream (`supremeai#3224` @ `52f465297`)

Seven gateway bugs received Batch-1 fixes in `Supremeai-bd/supremeai#3224` (synced into our Blood ports and verified CI green):

| UB | Fixed in `#3224` | Remaining follow-up |
|---|---|---|
| `UB-109` | `tool_schema_gate.py`: `TypeError` crash on valid `boolean` arguments fixed | `bool` accepted as numeric `minimum`/`maximum` bound |
| `UB-115` | `auth_rate_limit.py`: IP short-circuit before email bucket & `<=` boundary fixed | `_env_int` non-positive clamp |
| `UB-120` | `keygen.py`: `.strip()` on `JWT_SECRET` fixed | Secondary fallback checks |
| `UB-122` | `openai_parity_routes.py`: `_tool_iteration` stripped at ingress | Direct `enforce_model_permission()` callers |
| `UB-124` | `cache.py`: `bool`/non-numeric `temperature` & case-insensitive `Cache-Control` fixed | Secondary header edge cases |
| `UB-125` | `ttl_cache.py` / `image_cache.py`: partial hardening | Separator collision & negative TTL |
| `UB-127` | `logging_ring.py`: `get_logs(limit<=0)` fixed | `fallback_errors` substring matches |

---

## P0 — Critical Runtime Crashes, Broken Core Security & Secret Leaks (Batch 2A)

Fix immediately — each causes unhandled 500 crashes on valid/adversarial inputs, secret exposure, or inverted security semantics.

| UB | Upstream File(s) | Root Cause & Impact | Recommended Upstream PR Batch |
|---|---|---|---|
| **UB-179** | `apps/gateway/service/storage.py:160-1186` | **P0 SQLite crash + secret leak**: `verify_guest_token()` calls `row.get("expires_at", 0)` on `sqlite3.Row` (raises `AttributeError` on every valid guest token in SQLite mode); `_MEM_FALLBACK` `get_user_by_email()` returns `password_hash`; single-row revokers omit `AND revoked = 0`. | **PR Batch 2A-1 (Gateway Storage & Auth)** |
| **UB-176** | `apps/gateway/service/admin_auth.py:60-680` | **P0/P1 JWT header unverified + 500 crash**: `verify_admin_jwt()` never validates JWT header (`alg:"none"` / non-JSON header passes if HMAC matches) and crashes 500 on malformed/non-ASCII signatures; `" production "` disables `Secure` cookies; `quota=="unlimited"` grants admin. | **PR Batch 2A-1 (Gateway Storage & Auth)** |
| **UB-195** | `apps/core/security/{ip_blocklist_manager,rate_limiter,api_key_limiter,governance_policy}.py` | **P0/P1 inverted IP unblock + Lua bug + lockout**: `ip_blocklist_manager.release_ip()` writes `""` while `is_ip_blocked()` checks `val != "ok"` (released IPs stay permanently blocked; Redis down fails OPEN); `rate_limiter.py` Lua calls `ZSCORE` with timestamp instead of member & `get_reset_time()` calls `.split("_")` on float; `api_key_limiter._fallback_allow()` appends before checking cap (permanent lockout on retry); `governance_policy` allows `skills/.env`. | **PR Batch 2A-2 (Core Security Guards & Limiters)** |
| **UB-187** | `apps/core/{url_policy,secret_policy,web_learning_policy}.py` | **P0 uncaught `ValueError` crash + SSRF gaps**: `url_policy.parse_url()` reads `parsed.port` outside `try/except` (crashes on `:99999` / bad port); `host_literal_is_blocked("10.example.com") == True`; `web_learning_policy` allows `"localhost."` trailing-dot bypass. | **PR Batch 2A-3 (Core URL & Secret Policy)** |
| **UB-045** | `apps/gateway/model_churn_gate.py:317-334` | **P0 PR gate bypass**: `_registry_at()` passes absolute path to `git show <ref>:<path>`, failing silently and bypassing the churn gate on PRs. | **PR Batch 2A-4 (Gateway Gates & URL Safety)** |
| **UB-151** | `apps/gateway/service/url_open.py:48-100` | **P0/P1 unhandled `ValueError` crash**: crashes on any bracketed IPv6 URL; truncates parenthesized Wikipedia URLs; drops second URL. | **PR Batch 2A-4 (Gateway Gates & URL Safety)** |

---

## P1 — High-Severity Security, Authz, Isolation & Policy Bypasses (Batches 2B & 2C)

### Batch 2B — `apps/core/` Policy, Governance, FinOps, Brain & Routing

| UB | Upstream File(s) | Root Cause & Impact |
|---|---|---|
| **UB-194** | `apps/core/security/{upload_validator,origin_validator,prompt_injection,input_sanitizer}.py` | `validate_upload()` skips MIME check when `content_type == ""` and accepts dotfile `".py"`; `TrustedOriginMiddleware` adds `"testserver"` unconditionally in `ENV=production` and allows `*.testserver` via `endswith("." + h)`; `prompt_injection` single-pass redaction leaks nested injections (`ig<\|x\|>nore ...`); SQLi false-positives on `"update"` / `"create"`. |
| **UB-191** | `apps/core/finops/guard.py`, `apps/core/limits/rate_limit_quota.py` | `finops.guard.check()` bypasses `global_daily_tokens` when `not user_id` and fails OPEN on backend error; `usage_snapshot(top=0)` returns 1 row; `rate_limit_quota` case-sensitive `tier` lookup (`"PRO"` → `"free"`). |
| **UB-192** | `apps/core/services/brain/{router,security_policy,teaching_verifier}.py` | `_NEGATED_SECURITY_TEST_CUE` (`"without testing"`) overrides active production pentest cue (`guidance_only`); `normalize_target_host()` permits loopback/metadata IPs (`127.0.0.1`, `::1`, `169.254.169.254`); `build_route_plan()` throws `KeyError` on bad `complexity_hint` and checks `_SENSITIVE_MARKERS` only in `code`/`general`; `teaching_verifier` dedups goals/strategies independently and fails OPEN on baseline I/O error. |
| **UB-188** | `apps/core/policy/{ssot_provider,effective_policy,task_policy,capability_seam}.py` | `SSOTPolicyProvider.decide()` skips `definition.admin_only` check on `effect=="allow"`; `update_user()` can override admin `allow_submissions=False`; `max_retries` one-way ratchet; `"pay"` substring blocks `"Inspect the payload"`. |
| **UB-189** | `apps/core/governance/{policy_engine,routing_tiers}.py` | `PolicyAction.DENY` rules targeting `agent_roles`/`task_types` (without `providers`/`require_health_status`) never deny (`allowed=True`); `$0.05` default overrides `$0.10` coder rule; `routing_tiers.is_blocked(DENY) == False`. |
| **UB-196** | `apps/core/routing/{decision_engine,intent_router_v2,task_router}.py` | `intent_router_v2._route_regex()` ignores `negated` on keyword scores (`"do not deploy to production"` routes to `"deploy"`); `task_router._claim_specific()` bypasses `max_active_per_node`, `required_capabilities`, and `target_role`; `decision_engine.classify_task()` matches uppercase `"README"`/`"AGENTS"` against lowercased paths (dead match) and substring `"p0"` against `"step0"`; `decide()` allows `confidence > 1.0`. |
| **UB-012** | `apps/core/mcp_runtime/mcp_policy.py:87,119` | R0 keyword check precedes higher-risk classification — potential approval bypass depending on intended precedence. |

### Batch 2C — `apps/gateway/` Auth, Tenant Isolation, Passkeys & Routing

| UB | Upstream File(s) | Root Cause & Impact |
|---|---|---|
| **UB-175** | `apps/gateway/service/{passkey_auth,passkey_store}.py` | IPv6 `Host` split on `":"` corrupts RP ID (`"[::1]:8000"` → `"["`); non-browser origin accepts plaintext `http://`; `verify_login()` accepts `sign_count == 0` when `stored_sign_count > 0`; `_durable_config()` accepts `https://:secret@host`. |
| **UB-059** | `apps/gateway/service/memory_store.py:299-301,693-695` | Cross-user IDOR / overwrite in canonical conversation/memory updates. |
| **UB-050** | `apps/gateway/memory.py:67,89,97,230` | Cross-namespace data loss / leak when `namespace=""`. |
| **UB-055** | `apps/gateway/service/user_memory_engine.py:143-158,206-210` | Accidental durable profile deletion on ambiguous trigger phrases. |
| **UB-062 / UB-063 / UB-066** | `apps/gateway/main.py` | Unhandled 500 on upstream non-object JSON (`UB-062`); authz/DoS/validation gaps (`UB-063`); `create_app()` crash on documented DI arguments (`UB-066`). |
| **UB-031 / UB-043** | `apps/gateway/{memory_gate,model_churn_gate}.py` | Non-monotonic relevance gate bypass (`UB-031`); fail-closed churn gate bypass (`UB-043`). |
| **UB-079 / UB-100 / UB-116 / UB-118** | `apps/gateway/{stealth_webhook,service/relay_health,service/providers/web_engines}.py` | Broken `/api/chat` relay URL normalization (`UB-079`); pooled vs stdlib auth drift (`UB-100`); IPv6 `relay_health.snapshot()` corruption (`UB-116`); production whitespace-`ENV` localhost fallback & malformed IPv6 `ValueError` crash (`UB-118`). |
| **UB-103** | `apps/gateway/service/response_guard.py:114-129` | False-positive stub rejection of legitimate technical answers. |
| **UB-181 / UB-183 / UB-184 / UB-186** | `apps/gateway/service/{chat_completion/forward,compat/mcp_gateway,compat/admin_console,admin_squad_routes,model_binding_routes,config_layer_routes}.py` | Empty `ENVIRONMENT=""` shadows `ENV="production"` (`UB-181`); case-sensitive `"Bearer "` collapses tenants into `"default_user"` (`UB-183`); invalid admin passkey returns HTTP 200 (`UB-184`); non-constant-time superadmin `!=` and untyped L3 config overrides (`UB-186`). |

---

## Verification & Drift-Check Workflow

1. **Drift check against upstream `main`** (1 GitHub API call):
   ```sh
   python3 compare/check_upstream_drift.py --ref main
   python3 compare/check_upstream_drift.py --ref main --fail-on-drift --json
   ```
2. **After any upstream fix batch lands**, re-vendor the changed Python file(s) under `reference/python/`, update the matching Blood port + `UPSTREAM_BUGS.md` status row, and verify 100% green CI (`blood check && blood lint && blood test && bash compare/run_parity.sh`).

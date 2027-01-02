# Agent A (core side): mcp_policy, mcp_allowlist, text_helpers, json_helpers, correlation, tower_authz.
# Sourced by compare/run_parity.sh. Uses its suite() function and status variable.

# text_helpers corpus is generated (2 MB, all BMP code points), so it is not committed.
python3 compare/gen_text_helpers_corpus.py > build/corpus_text_helpers.txt
suite text_helpers build/corpus_text_helpers.txt compare/run_text_helpers_python.py text_helpers_harness.main

suite json_helpers compare/corpus/json_helpers.txt compare/run_json_helpers_python.py json_helpers_harness.main

suite correlation compare/corpus/correlation.txt compare/run_correlation_python.py correlation_harness.main

# mcp_audit corpus is generated (about 800 ops, not committed).
python3 compare/gen_mcp_audit_corpus.py > build/corpus_mcp_audit.txt
suite mcp_audit build/corpus_mcp_audit.txt compare/run_mcp_audit_python.py mcp_audit_harness.main

# governance (pure part): risk classification, budgets, authorize. Persistence is out of scope.
suite governance compare/corpus/governance.txt compare/run_governance_python.py governance_harness.main

# intent_parser (rule-based part; the model router call is out of scope).
suite intent_parser compare/corpus/intent_parser.txt compare/run_intent_parser_python.py intent_parser_harness.main

# mcp_client (endpoint derivation and tag discovery; the SDK transports are out of scope).
suite mcp_client compare/corpus/mcp_client.txt compare/run_mcp_client_python.py mcp_client_harness.main

suite tower_authz compare/corpus/tower_authz.txt compare/run_tower_authz_python.py tower_authz_harness.main

# capability_registry (lifecycle core, in-memory; JSON and float fields out of this slice).
suite capability_registry compare/corpus/capability_registry.txt compare/run_capability_registry_python.py capability_registry_harness.main
# capability_node (CapabilityNodeBridge + GovernedCapabilityExecutor; registry in-memory SQLite; record_usage traced).
suite capability_node compare/corpus/capability_node.txt compare/run_capability_node_python.py capability_node_harness.main
# registry (PlatformRegistry: dict semantics, ten preloaded platforms; clock faked for timestamps).
suite registry compare/corpus/registry.txt compare/run_registry_python.py registry_harness.main

# platform_learner (pure part of learn_from_docs: fetch shaping, prompt, LLM text cleaning, fallback, profile; HTTP, LLM and Firestore are stubbed or out of slice).
suite platform_learner compare/corpus/platform_learner.txt compare/run_platform_learner_python.py platform_learner_harness.main

# deployment_tracker (in-memory core: start, finish, get, list by resource and commit, trace; SQLite schema, uuid default and singleton out of slice).
suite deployment_tracker compare/corpus/deployment_tracker.txt compare/run_deployment_tracker_python.py deployment_tracker_harness.main

# task_engine (in-memory core: submit, get, list, transition, cancel, plan, artifact, verify, deliver; SQLite, uuid, correlation context and dict scope out of slice).
suite task_engine compare/corpus/task_engine.txt compare/run_task_engine_python.py task_engine_harness.main

# source_governance (in-memory core: discover, sources, transition, is_allowed, policies and match, learned items, prune; SQLite schema, uuid defaults, provenance, singleton out of slice).
suite source_governance compare/corpus/source_governance.txt compare/run_source_governance_python.py source_governance_harness.main

# experience_db (SQLite store: record and newest-first get; degraded and :memory: modes; vector side out of slice, find is always empty).
suite experience_db compare/corpus/experience_db.txt compare/run_experience_db_python.py experience_db_harness.main

# supabase_vector_backend (SupabaseVectorBackend: sticky is_available cache, uuid5 upsert payload shaping & UTF-8 truncation, match_experiences RPC params & query row normalization).
suite supabase_vector_backend compare/corpus/supabase_vector_backend.txt compare/run_supabase_vector_backend_python.py supabase_vector_backend_harness.main

# mcp_skeleton (full dispatch: categories, manifest, all 9 ACT TypeError per UB-016, all 15 OBSERVE/ANALYZE handlers).
suite mcp_skeleton compare/corpus/mcp_skeleton.txt compare/run_mcp_skeleton_python.py mcp_skeleton_harness.main

suite mcp_policy compare/corpus/mcp_policy.txt compare/run_mcp_policy_python.py mcp_policy_harness.main
suite mcp_allowlist compare/corpus/mcp_allowlist.txt compare/run_mcp_allowlist_python.py mcp_allowlist_harness.main

# health_model (pure part: normaliser, severity, composite, consumers, regression; SQL and record() out of slice).
suite health_model compare/corpus/health_model.txt compare/run_health_model_python.py health_model_harness.main

# resource_registry (pure part: in-memory CRUD with SQL-equivalent results, adapter table, control dispatch; SQLite schema and JSON columns out of slice).
suite resource_registry compare/corpus/resource_registry.txt compare/run_resource_registry_python.py resource_registry_harness.main

# approval_workflow (pure part: propose/dedup/cooldown, decide, execute, lists, requires_approval; SQL schema and JSON columns out of slice).
suite approval_workflow compare/corpus/approval_workflow.txt compare/run_approval_workflow_python.py approval_workflow_harness.main

# learning_loop (pure part: stage vocabulary, signals and opportunities in memory, advance_stage validation, list filters; SQLite schema, evidence JSON, uuid/datetime defaults and the EWC float stub out of slice).
suite learning_loop compare/corpus/learning_loop.txt compare/run_learning_loop_python.py learning_loop_harness.main

# utils (api_key_resolver, client_ip XFF part; env table passed explicitly; _trusted_proxy_count is an argument).
suite utils compare/corpus/utils.txt compare/run_utils_python.py utils_harness.main

# Core Policy, Governance & Guard suites (Batch C1: 20 upstream apps/core/ files @ 9d5065c).
suite core_url_and_secret_policy compare/corpus/core_url_and_secret_policy.txt compare/run_core_url_and_secret_policy_python.py core_url_and_secret_policy_harness.main
suite core_policy_engine compare/corpus/core_policy_engine.txt compare/run_core_policy_engine_python.py core_policy_engine_harness.main
suite core_governance compare/corpus/core_governance.txt compare/run_core_governance_python.py core_governance_harness.main
suite core_cost_and_output_guard compare/corpus/core_cost_and_output_guard.txt compare/run_core_cost_and_output_guard_python.py core_cost_and_output_guard_harness.main

# Core Limits/FinOps & Brain Verifier/Planner suites (Phase 3.1 + 3.4 @ 52f465297).
suite core_limits_and_finops compare/corpus/core_limits_and_finops.txt compare/run_core_limits_and_finops_python.py core_limits_and_finops_harness.main
suite core_brain_router_and_security compare/corpus/core_brain_router_and_security.txt compare/run_core_brain_router_and_security_python.py core_brain_router_and_security_harness.main
suite core_brain_planner_and_contracts compare/corpus/core_brain_planner_and_contracts.txt compare/run_core_brain_planner_and_contracts_python.py core_brain_planner_and_contracts_harness.main
suite core_security_input_and_origin compare/corpus/core_security_input_and_origin.txt compare/run_core_security_input_and_origin_python.py core_security_input_and_origin_harness.main
suite core_security_guards_and_limits compare/corpus/core_security_guards_and_limits.txt compare/run_core_security_guards_and_limits_python.py core_security_guards_and_limits_harness.main
suite core_routing_decisions compare/corpus/core_routing_decisions.txt compare/run_core_routing_decisions_python.py core_routing_decisions_harness.main

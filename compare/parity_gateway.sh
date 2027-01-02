# Agent B (gateway side): circuit breaker (+ fixed), sanitization, rate limit (+ fixed),
# model_horizon, model_registry, dynamic_llm_router tombstone, memory_gate,
# dual_pool_priority_router, provider_chain, model_churn_gate, gateway_config, memory,
# user_memory_engine, memory_store, gateway_main, gateway_service_app,
# tool_pruner, metrics_exporter, stealth_webhook,
# trivial_input, response_guard, free_route_policy,
# stream_sanitizer, tool_schema_gate, adaptive_routing, route_arbiter,
# gateway_middleware, auth_rate_limit, relay_health, request_trace,
# web_engines, web_engine_health,
# keygen, auth_identity, key_type_policy, webauthn_codec,
# gateway_caches, gateway_helpers,
# gateway_security_policies, url_open, moderation, web_grounding,
# chat_routing, epistemic_context,
# embeddings, attachments, chat_streaming_and_discovery, brain_adapter,
# chat_tool_loop, gateway_media_and_prefs,
# key_pool, provider_adapters, model_binding_store, passkey_auth,
# admin_jwt_and_totp, gateway_infra_helpers,
# gateway_storage, web_session_provider, chat_completion_core, openapi_validator,
# compat_workspace_and_hitl, compat_admin_and_account,
# gateway_frontend_and_speech_routes, gateway_api_routes.
# Sourced by compare/run_parity.sh. Uses its suite() function and status variable.

suite dynamic_llm_router compare/corpus/dynamic_llm_router.txt compare/run_dynamic_llm_router_python.py dynamic_llm_router_harness.main
suite memory_gate compare/corpus/memory_gate.txt compare/run_memory_gate_python.py memory_gate_harness.main
suite dual_pool_priority_router compare/corpus/dual_pool_priority_router.txt compare/run_dual_pool_priority_router_python.py dual_pool_priority_router_harness.main
suite provider_chain compare/corpus/provider_chain.txt compare/run_provider_chain_python.py provider_chain_harness.main
suite model_churn_gate compare/corpus/model_churn_gate.txt compare/run_model_churn_gate_python.py model_churn_gate_harness.main
suite gateway_config compare/corpus/gateway_config.txt compare/run_gateway_config_python.py gateway_config_harness.main
suite memory compare/corpus/memory.txt compare/run_memory_python.py memory_harness.main
suite user_memory_engine compare/corpus/user_memory_engine.txt compare/run_user_memory_engine_python.py user_memory_engine_harness.main
suite memory_store compare/corpus/memory_store.txt compare/run_memory_store_python.py memory_store_harness.main
suite gateway_main compare/corpus/gateway_main.txt compare/run_gateway_main_python.py gateway_main_harness.main
suite gateway_service_app compare/corpus/gateway_service_app.txt compare/run_gateway_service_app_python.py gateway_service_app_harness.main
suite tool_pruner compare/corpus/tool_pruner.txt compare/run_tool_pruner_python.py tool_pruner_harness.main
suite metrics_exporter compare/corpus/metrics_exporter.txt compare/run_metrics_exporter_python.py metrics_exporter_harness.main
suite stealth_webhook compare/corpus/stealth_webhook.txt compare/run_stealth_webhook_python.py stealth_webhook_harness.main
suite trivial_input compare/corpus/trivial_input.txt compare/run_trivial_input_python.py trivial_input_harness.main
suite response_guard compare/corpus/response_guard.txt compare/run_response_guard_python.py response_guard_harness.main
suite free_route_policy compare/corpus/free_route_policy.txt compare/run_free_route_policy_python.py free_route_policy_harness.main
suite stream_sanitizer compare/corpus/stream_sanitizer.txt compare/run_stream_sanitizer_python.py stream_sanitizer_harness.main
suite tool_schema_gate compare/corpus/tool_schema_gate.txt compare/run_tool_schema_gate_python.py tool_schema_gate_harness.main
suite adaptive_routing compare/corpus/adaptive_routing.txt compare/run_adaptive_routing_python.py adaptive_routing_harness.main
suite route_arbiter compare/corpus/route_arbiter.txt compare/run_route_arbiter_python.py route_arbiter_harness.main
suite gateway_middleware compare/corpus/gateway_middleware.txt compare/run_gateway_middleware_python.py gateway_middleware_harness.main
suite auth_rate_limit compare/corpus/auth_rate_limit.txt compare/run_auth_rate_limit_python.py auth_rate_limit_harness.main
suite relay_health compare/corpus/relay_health.txt compare/run_relay_health_python.py relay_health_harness.main
suite request_trace compare/corpus/request_trace.txt compare/run_request_trace_python.py request_trace_harness.main
suite web_engines compare/corpus/web_engines.txt compare/run_web_engines_python.py web_engines_harness.main
suite web_engine_health compare/corpus/web_engine_health.txt compare/run_web_engine_health_python.py web_engine_health_harness.main
suite keygen compare/corpus/keygen.txt compare/run_keygen_python.py keygen_harness.main
suite auth_identity compare/corpus/auth_identity.txt compare/run_auth_identity_python.py auth_identity_harness.main
suite key_type_policy compare/corpus/key_type_policy.txt compare/run_key_type_policy_python.py key_type_policy_harness.main
suite webauthn_codec compare/corpus/webauthn_codec.txt compare/run_webauthn_codec_python.py webauthn_codec_harness.main
suite gateway_caches compare/corpus/gateway_caches.txt compare/run_gateway_caches_python.py gateway_caches_harness.main
suite gateway_helpers compare/corpus/gateway_helpers.txt compare/run_gateway_helpers_python.py gateway_helpers_harness.main
suite gateway_security_policies compare/corpus/gateway_security_policies.txt compare/run_gateway_security_policies_python.py gateway_security_policies_harness.main
suite url_open compare/corpus/url_open.txt compare/run_url_open_python.py url_open_harness.main
suite moderation compare/corpus/moderation.txt compare/run_moderation_python.py moderation_harness.main
suite web_grounding compare/corpus/web_grounding.txt compare/run_web_grounding_python.py web_grounding_harness.main
suite chat_routing compare/corpus/chat_routing.txt compare/run_chat_routing_python.py chat_routing_harness.main
suite epistemic_context compare/corpus/epistemic_context.txt compare/run_epistemic_context_python.py epistemic_context_harness.main
suite embeddings compare/corpus/embeddings.txt compare/run_embeddings_python.py embeddings_harness.main
suite attachments compare/corpus/attachments.txt compare/run_attachments_python.py attachments_harness.main
suite chat_streaming_and_discovery compare/corpus/chat_streaming_and_discovery.txt compare/run_chat_streaming_and_discovery_python.py chat_streaming_and_discovery_harness.main
suite brain_adapter compare/corpus/brain_adapter.txt compare/run_brain_adapter_python.py brain_adapter_harness.main
suite chat_tool_loop compare/corpus/chat_tool_loop.txt compare/run_chat_tool_loop_python.py chat_tool_loop_harness.main
suite gateway_media_and_prefs compare/corpus/gateway_media_and_prefs.txt compare/run_gateway_media_and_prefs_python.py gateway_media_and_prefs_harness.main
suite key_pool compare/corpus/key_pool.txt compare/run_key_pool_python.py key_pool_harness.main
suite provider_adapters compare/corpus/provider_adapters.txt compare/run_provider_adapters_python.py provider_adapters_harness.main
suite model_binding_store compare/corpus/model_binding_store.txt compare/run_model_binding_store_python.py model_binding_store_harness.main
suite passkey_auth compare/corpus/passkey_auth.txt compare/run_passkey_auth_python.py passkey_auth_harness.main
suite admin_jwt_and_totp compare/corpus/admin_jwt_and_totp.txt compare/run_admin_jwt_and_totp_python.py admin_jwt_and_totp_harness.main
suite gateway_infra_helpers compare/corpus/gateway_infra_helpers.txt compare/run_gateway_infra_helpers_python.py gateway_infra_helpers_harness.main
suite gateway_storage compare/corpus/gateway_storage.txt compare/run_gateway_storage_python.py gateway_storage_harness.main
suite web_session_provider compare/corpus/web_session_provider.txt compare/run_web_session_provider_python.py web_session_provider_harness.main
suite chat_completion_core compare/corpus/chat_completion_core.txt compare/run_chat_completion_core_python.py chat_completion_core_harness.main
suite openapi_validator compare/corpus/openapi_validator.txt compare/run_openapi_validator_python.py openapi_validator_harness.main
suite compat_workspace_and_hitl compare/corpus/compat_workspace_and_hitl.txt compare/run_compat_workspace_and_hitl_python.py compat_workspace_and_hitl_harness.main
suite compat_admin_and_account compare/corpus/compat_admin_and_account.txt compare/run_compat_admin_and_account_python.py compat_admin_and_account_harness.main
suite gateway_frontend_and_speech_routes compare/corpus/gateway_frontend_and_speech_routes.txt compare/run_gateway_frontend_and_speech_routes_python.py gateway_frontend_and_speech_routes_harness.main
suite gateway_api_routes compare/corpus/gateway_api_routes.txt compare/run_gateway_api_routes_python.py gateway_api_routes_harness.main

suite circuit_breaker compare/corpus/circuit_breaker.txt compare/run_python.py harness.main
suite sanitization compare/corpus/sanitization.txt compare/run_sanitization_python.py sanitization_harness.main
suite rate_limit compare/corpus/rate_limit.txt compare/run_rate_python.py rate_harness.main
suite model_horizon compare/corpus/model_horizon.txt compare/run_model_horizon_python.py model_horizon_harness.main
suite model_registry compare/corpus/model_registry.txt compare/run_model_registry_python.py model_registry_harness.main

# FIXED rate limiter (UB-008, UB-011): must match its own Python reference exactly.
suite rate_limit_fixed compare/corpus/rate_limit.txt compare/run_rate_fixed_python.py fixed_rate_harness.main

# FIXED variant (UB-001, UB-002): must match its own Python reference exactly.
suite circuit_breaker_fixed compare/corpus/circuit_breaker.txt compare/run_python_fixed.py fixed_harness.main

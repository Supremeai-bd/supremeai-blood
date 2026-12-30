#!/usr/bin/env bash
# Runs each corpus through its Python reference and its Blood port, then diffs the outputs.
# Exit 0 only when every suite's output is byte-identical to the Python side.
set -euo pipefail

cd "$(dirname "$0")/.."
BLOOD="${BLOOD_BIN:-blood}"
mkdir -p build
status=0

# suite NAME CORPUS PYTHON_SCRIPT BLOOD_MAIN
suite() {
    local name="$1" corpus="$2" py="$3" main="$4"
    echo "== parity: $name =="
    python3 "$py" < "$corpus" > "build/out_${name}_python.txt"
    "$BLOOD" build "$main" -o "build/${name}_blood"
    "build/${name}_blood" < "$corpus" > "build/out_${name}_blood.txt"
    local ops py_lines
    ops=$(wc -l < "$corpus")
    py_lines=$(wc -l < "build/out_${name}_python.txt")
    if [ "$py_lines" -ne "$ops" ]; then
        echo "python side produced $py_lines lines for $ops ops" >&2
        status=1
        return
    fi
    if diff -u "build/out_${name}_python.txt" "build/out_${name}_blood.txt" | head -200; then
        echo "PARITY OK ($name): $(wc -l < "build/out_${name}_blood.txt") lines identical"
    else
        echo "PARITY FAIL ($name)" >&2
        status=1
    fi
}

# text_helpers corpus is generated (2 MB, all BMP code points), so it is not committed.
mkdir -p build
python3 compare/gen_text_helpers_corpus.py > build/corpus_text_helpers.txt
suite text_helpers build/corpus_text_helpers.txt compare/run_text_helpers_python.py text_helpers_harness.main

suite json_helpers compare/corpus/json_helpers.txt compare/run_json_helpers_python.py json_helpers_harness.main

suite correlation compare/corpus/correlation.txt compare/run_correlation_python.py correlation_harness.main

suite tower_authz compare/corpus/tower_authz.txt compare/run_tower_authz_python.py tower_authz_harness.main
suite dynamic_llm_router compare/corpus/dynamic_llm_router.txt compare/run_dynamic_llm_router_python.py dynamic_llm_router_harness.main

suite circuit_breaker compare/corpus/circuit_breaker.txt compare/run_python.py harness.main
suite sanitization compare/corpus/sanitization.txt compare/run_sanitization_python.py sanitization_harness.main
suite rate_limit compare/corpus/rate_limit.txt compare/run_rate_python.py rate_harness.main
suite mcp_policy compare/corpus/mcp_policy.txt compare/run_mcp_policy_python.py mcp_policy_harness.main
suite mcp_allowlist compare/corpus/mcp_allowlist.txt compare/run_mcp_allowlist_python.py mcp_allowlist_harness.main
suite model_horizon compare/corpus/model_horizon.txt compare/run_model_horizon_python.py model_horizon_harness.main
suite model_registry compare/corpus/model_registry.txt compare/run_model_registry_python.py model_registry_harness.main

# FIXED rate limiter (UB-008, UB-011): must match its own Python reference exactly.
suite rate_limit_fixed compare/corpus/rate_limit.txt compare/run_rate_fixed_python.py fixed_rate_harness.main

# FIXED variant (UB-001, UB-002): must match its own Python reference exactly.
suite circuit_breaker_fixed compare/corpus/circuit_breaker.txt compare/run_python_fixed.py fixed_harness.main

# Informational: how many operations the fix changes vs upstream (not a pass/fail gate).
echo "== fix impact (upstream vs fixed, Python only) =="
python3 compare/measure_fix.py || status=1
python3 compare/measure_rate_fix.py || status=1

exit $status

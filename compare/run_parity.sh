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

suite circuit_breaker compare/corpus/circuit_breaker.txt compare/run_python.py harness.main
suite sanitization compare/corpus/sanitization.txt compare/run_sanitization_python.py sanitization_harness.main

exit $status

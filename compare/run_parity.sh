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

# Suites are split by owner. Each file only adds suite() calls.
# shellcheck source=parity_core.sh
source compare/parity_core.sh
# shellcheck source=parity_gateway.sh
source compare/parity_gateway.sh

# Informational: how many operations the fix changes vs upstream (not a pass/fail gate).
echo "== fix impact (upstream vs fixed, Python only) =="
python3 compare/measure_fix.py || status=1
python3 compare/measure_rate_fix.py || status=1

exit $status

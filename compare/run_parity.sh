#!/usr/bin/env bash
# Runs the same operation script through the Python reference and the Blood port, then diffs them.
# Exit 0 only when every output line is byte-identical.
set -euo pipefail

cd "$(dirname "$0")/.."
BLOOD="${BLOOD_BIN:-blood}"
CORPUS=compare/corpus/circuit_breaker.txt
mkdir -p build

python3 compare/run_python.py < "$CORPUS" > build/out_python.txt
"$BLOOD" build harness.main -o build/harness_blood
build/harness_blood < "$CORPUS" > build/out_blood.txt

lines_py=$(wc -l < build/out_python.txt)
lines_blood=$(wc -l < build/out_blood.txt)
if [ "$lines_py" -ne "$(wc -l < "$CORPUS")" ]; then
    echo "python side produced $lines_py lines for $(wc -l < "$CORPUS") ops" >&2
    exit 1
fi
if ! diff -u build/out_python.txt build/out_blood.txt | head -200; then
    echo "PARITY FAIL" >&2
    exit 1
fi
echo "PARITY OK: $lines_py operations, python=$lines_py blood=$lines_blood lines identical"

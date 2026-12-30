# supremeai-blood

A test project that re-implements parts of the Python gateway
([Supremeai-bd/supremeai](https://github.com/Supremeai-bd/supremeai), `apps/gateway`) in the
[Blood](https://github.com/anomalyco/blood) language, so the two versions can be compared
on identical inputs.

## Status

| Unit | Python source (supremeai @ 9d5065c) | Blood port | Parity |
|---|---|---|---|
| Circuit breaker | `apps/gateway/circuit_breaker.py` | `circuit_breaker.blood` | corpus diff (`compare/`) |

Next candidates: `sanitization.py` (regex redaction), `rate_limit.py` (sliding window, in-memory half only).

## Layout

- `circuit_breaker.blood`: the Blood port.
- `circuit_breaker_tests.blood`: Blood unit tests (`blood test`).
- `harness.blood`: stdin/stdout driver for the Blood port.
- `reference/python/circuit_breaker.py`: vendored copy of the upstream Python module, unchanged.
- `compare/gen_corpus.py`: deterministic generator for the operation script.
- `compare/corpus/circuit_breaker.txt`: the generated script (7,505 operations, 5 configs).
- `compare/run_python.py`: runs the script through the Python reference.
- `compare/run_parity.sh`: builds the harness, runs both sides, diffs the outputs.
- `.github/workflows/blood.yml`: installs Blood v0.0.28 and runs check, lint, test and parity.

## Run it

```sh
blood check && blood lint && blood test
bash compare/run_parity.sh
```

Blood is not in the sandbox, and its release assets are blocked there, so the Blood side is verified
only on GitHub Actions. The Python side and the test expectations were checked locally against the reference.

## Semantic differences from the Python original

- `now` is an explicit `u64` argument (integer seconds), not a monotonic clock read. The harness
  drives both sides from the same timestamps.
- Parity covers integer clocks only. Python `float` seconds are not compared at fractional values.
- No lock: a breaker value has a single owner.

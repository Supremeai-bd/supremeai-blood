#!/usr/bin/env python3
"""Deterministic corpus generator for provider_chain parity testing."""
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "corpus", "provider_chain.txt")


def main() -> int:
    rng = random.Random(20261232)
    lines: list[str] = []

    def emit(*parts: str) -> None:
        lines.append("\t".join(parts))

    # --- Section 1: completions_url ---
    for base in [
        "",
        "/",
        "https://api.openai.com/v1",
        "https://api.openai.com/v1/",
        "https://api.openai.com/v1///",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "https://api.example.com",
        "https://api.example.com/",
        "https://api.example.com/v1/chat/completions",
        "https://api.example.com/v1/chat/completions/",
        "https://api.example.com/custom/chat/completions",
        "https://api.example.com/myv1",
        "https://api.example.com/myopenai",
        "https://api.example.com/openai/v1beta",
    ]:
        emit("url", base)

    # --- Section 2: is_failover_status ---
    for st in [200, 201, 204, 301, 302, 400, 401, 402, 403, 404, 405, 408, 422, 429, 500, 501, 502, 503, 504, 520, 524]:
        emit("failover", str(st))

    # --- Section 3: is_valid_secret & is_shared_pool_key_env ---
    for val in [
        "", "short", "1234567", "12345678", "dummy", "unset", "none", "null",
        "placeholder", "PLACEHOLDER", "changeme", "ChangeMe", "undefined",
        "xxxxxxxx", "XXXXXXXX", "xxxxxxxxx", "x*12345678", "X*abcdef12",
        "xxx1234567", "ax*1234567", "gsk_valid_key_1", "sk-or-v1-abcdefgh",
    ]:
        emit("secret", val)

    for name in [
        "", "GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_MODEL", "groq_api_key_model",
        "GROQ_API_KEY_URL", "GROQ_API_KEY_BASE_URL", "GROQ_API_KEY_MONITOR",
        "GROQ_API_KEY_DEPLOYMENT_MONITOR", "MONITOR_GROQ_API_KEY", "URL_GROQ_API_KEY",
    ]:
        emit("shared", name)

    # --- Section 4: AttemptResult.retry_after_s ---
    emit("retry_after")
    emit("retry_after", "x-other=10")
    emit("retry_after", "Retry-After=10")
    emit("retry_after", "retry-after=0")
    emit("retry_after", "retry-after=12.5")
    emit("retry_after", "retry-after=  3.25  ")
    emit("retry_after", "retry-after=-1.5")
    emit("retry_after", "retry-after=+2.0")
    emit("retry_after", "retry-after=1e2")
    emit("retry_after", "retry-after=inf")
    emit("retry_after", "retry-after=-inf")
    emit("retry_after", "retry-after=nan")
    emit("retry_after", "retry-after=Wed, 21 Oct 2026 07:28:00 GMT")
    emit("retry_after", "retry-after=")
    emit("retry_after", "retry-after=   ")
    emit("retry_after", "retry-after=1", "retry-after=9.5")

    # --- Section 5: forwarded_body ---
    emit("body")
    emit("body", 'model="gpt-4"', "stream=true", "unknown=42")
    emit("body", "messages=null", "temperature=0.5", "top_p=null")
    emit(
        "body",
        'response_format={"type":"json_object"}',
        'tool_choice="auto"',
        'tools=[{"type":"function"}]',
        "n=2",
        'user="alice"',
        "seed=7",
        "frequency_penalty=0.1",
        "presence_penalty=0.2",
        'stop=["END"]',
        "max_completion_tokens=256",
        "max_tokens=128",
        "top_p=0.9",
        "temperature=0.7",
        'messages=[{"role":"user","content":"hi"}]',
        "stream=true",
        'model="drop-me"',
    )
    emit("body", "temperature=0.1", "temperature=null", "max_tokens=null", "max_tokens=64")

    # --- Section 6: resolve_provider_base_key & collect_provider_keys ---
    all_providers = [
        "groq", "openai", "openrouter", "gemini", "mistral", "anthropic",
        "deepseek", "cerebras", "sambanova", "kilo", "cohere", "custom", "GROQ",
    ]
    for p in all_providers:
        emit("resolve", p)
    emit("resolve", "groq", "SUPREMEAI_PROVIDER_BASE_GROQ=https://custom.groq/v1", "SUPREMEAI_PROVIDER_KEY_GROQ=gsk_primary_11")
    emit("resolve", "groq", "SUPREMEAI_PROVIDER_BASE_GROQ=", "SUPREMEAI_PROVIDER_KEY_GROQ=", "GROQ_API_KEY=gsk_fb_1111,gsk_fb_2222")
    # UB-040b: whitespace-only GROQ_API_KEY short-circuits fallback to GROQ_API_KEYS
    emit("resolve", "groq", "GROQ_API_KEY=   ", "GROQ_API_KEYS=gsk_real_key_1234")
    emit("resolve", "groq", "GROQ_API_KEY=,gsk_after_comma", "GROQ_API_KEYS=gsk_real_key_1234")
    emit("resolve", "gemini", "GOOGLE_API_KEY=goog_key_1234")
    emit("resolve", "gemini", "JULES_API_KEY=jules_key_1234")
    emit("resolve", "cohere", "COHERE_API_KEY_3=coh_key_3333")
    emit("resolve", "custom", "SUPREMEAI_PROVIDER_BASE_CUSTOM=https://c.io", "SUPREMEAI_PROVIDER_KEY_CUSTOM=cust_key_1234")
    emit("resolve", "custom", "SUPREMEAI_PROVIDER_BASE_CUSTOM=", "SUPREMEAI_PROVIDER_KEY_CUSTOM=")

    # collect_provider_keys edge cases including UB-040a quoted env vars, dedup, order, exclusions
    emit("collect", "groq", "NONE")
    emit("collect", "groq", "EMPTY")
    emit("collect", "groq", "short")
    emit("collect", "groq", "gsk_direct_1234")
    emit("collect", "groq", '"gsk_12345678"', 'GROQ_API_KEY="gsk_12345678"')
    emit(
        "collect",
        "groq",
        "gsk_direct_1234",
        "SUPREMEAI_PROVIDER_KEY_GROQ=gsk_direct_1234, placeholder, gsk_pool_1111",
        "GROQ_API_KEY=gsk_pool_1111, gsk_named_2222",
        "GROQ_API_KEYS=gsk_named_3333,xxxxxxxx",
        "GROQ_API_KEY_2='gsk_wild_4444,gsk_wild_5555'",
        "GROQ_API_KEY_MONITOR=gsk_monitor_skip",
        "GROQ_API_KEY_BASE_URL=https://skip.url",
        "GROQ_API_KEY_MODEL=llama-skip-model",
        "groq_key_lower='\"gsk_lower_6666\"'",
        "GROQ_API_KEYX=gsk_wrong_boundary",
    )
    emit(
        "collect",
        "gemini",
        "NONE",
        "GEMINI_API_KEY=gem_key_1111",
        "GOOGLE_API_KEY=goog_key_2222",
        "JULES_API_KEY=jules_key_3333",
        "GOOGLE_API_KEY_2=goog_key_4444",
        "JULES_API_KEY_ALT=jules_key_5555",
        "JULES_API_KEY_MONITOR=jules_mon_skip",
    )

    # --- Section 7: execute_chain deterministic scenarios ---
    # Empty chain
    emit("exec", "100", "0", "-", "-")
    emit("exec", "100", "1", "-", "-")
    # Direct 200 & 302 (UB-039b)
    emit("exec", "100", "0", "groq:m1,openai:m2", "ok:200:12:hi")
    emit("exec", "100", "0", "groq:m1,openai:m2", "ok:302:8:redir")
    # Failover across 404, 429, 500, 502, 503, 504, 401, 403, transport_error (>200 char detail!)
    long_err = "E" * 235
    emit(
        "exec",
        "100",
        "0",
        "p1:m1,p2:m2,p3:m3,p4:m4,p5:m5",
        f"ok:404:10:nf;ok:429:20:rl;ok:401:5:unauth;err:{long_err};ok:200:15:done",
    )
    emit(
        "exec",
        "100",
        "0",
        "p1:m1,p2:m2,p3:m3",
        f"ok:500:10:e1;ok:403:11:e2;err:{long_err}",
    )
    # Non-retryable 400, 408, 422, 520 passthrough (UB-039a)
    for st in [400, 408, 422, 520]:
        emit("exec", "100", "1", "groq:m1,openai:m2", f"ok:{st}:25:pass")
        emit("cb_state", "groq")

    # UB-038: circuit breaker fail-open (exhausted drops circuit_open rows; success leaves breaker OPEN!)
    emit("cb_init", "1", "60", "1")
    emit("cb_fail", "100", "groq")
    emit("cb_fail", "100", "openai")
    emit("exec", "110", "1", "groq:m1,openai:m2", "ok:500:10:e1;ok:503:12:e2")
    emit("exec", "115", "1", "groq:m1,openai:m2", "ok:200:7:recovered")
    emit("cb_state", "groq")
    emit("cb_state", "openai")
    # Partial open (only groq open, openai closed) -> NO fail-open, ledger keeps circuit_open!
    emit("cb_ok", "openai")
    emit("exec", "120", "1", "groq:m1,openai:m2", "ok:502:9:down")
    # After cooldown expires (t=160), groq moves to HALF_OPEN and succeeds -> CLOSED!
    emit("exec", "160", "1", "groq:m1,openai:m2", "ok:200:6:healed")
    emit("cb_state", "groq")

    # --- Section 8: rotate (attempt_with_key_rotation / _default_attempt) ---
    emit("rotate", "groq", "llama", "-")
    emit("rotate", "unknown", "m1", "ok:200:1:hi", "SUPREMEAI_PROVIDER_KEY_UNKNOWN=unk_key_123456")
    emit(
        "rotate",
        "groq",
        "llama",
        "ok:429:1:rl;ok:401:1:ua;ok:200:1:yay",
        "GROQ_API_KEY=gsk_key_one_1,gsk_key_two_2,gsk_key_three",
    )
    emit(
        "rotate",
        "groq",
        "llama",
        "ok:403:1:forb;ok:500:1:stop;ok:200:1:never",
        "GROQ_API_KEY=gsk_key_one_1,gsk_key_two_2,gsk_key_three",
    )
    emit(
        "rotate",
        "groq",
        "llama",
        "ok:429:1:rl;err:conn_reset",
        "GROQ_API_KEY=gsk_key_one_1,gsk_key_two_2",
    )
    emit(
        "rotate",
        "groq",
        "llama",
        "err:timeout1;err:timeout2",
        "GROQ_API_KEY=gsk_key_one_1,gsk_key_two_2",
    )
    emit(
        "rotate",
        "GEMINI",
        "gemini-flash",
        "err:drop;ok:200:1:ok_gem",
        "GEMINI_API_KEY=gem_key_1111",
        "GOOGLE_API_KEY=goog_key_2222",
    )

    # --- Section 9: Randomized fuzz stress (500+ ops) ---
    provs = ["groq", "openai", "openrouter", "gemini", "mistral", "deepseek"]
    statuses = [200, 200, 201, 302, 400, 401, 403, 404, 408, 422, 429, 500, 502, 503, 504, 520]

    for trial in range(5):
        thresh = rng.choice([1, 2, 3])
        cool = rng.choice([10, 30, 60])
        emit("cb_init", str(thresh), str(cool), "1")
        now = 1000 + trial * 1000
        for step in range(90):
            now += rng.choice([0, 1, 5, 15, 35, 70])
            roll = rng.random()
            if roll < 0.70:
                k = rng.randint(1, 4)
                chain_eps = [f"{rng.choice(provs)}:m{j}" for j in range(k)]
                n_calls = k * 2
                specs = []
                for _ in range(n_calls):
                    if rng.random() < 0.22:
                        specs.append(f"err:boom_{rng.randint(1,99)}")
                    else:
                        st = rng.choice(statuses)
                        lat = rng.randint(1, 500)
                        specs.append(f"ok:{st}:{lat}:b{st}")
                use_cb = "1" if rng.random() < 0.8 else "0"
                emit("exec", str(now), use_cb, ",".join(chain_eps), ";".join(specs))
            elif roll < 0.85:
                emit("cb_state", rng.choice(provs))
            else:
                p = rng.choice(["groq", "openai", "gemini", "cohere", "kilo"])
                env_pairs = []
                if rng.random() < 0.7:
                    env_pairs.append(f"{p.upper()}_API_KEY={p}_key_111111,{p}_key_222222")
                if rng.random() < 0.4:
                    env_pairs.append(f"{p.upper()}_API_KEY_2='{p}_key_333333'")
                if rng.random() < 0.3:
                    env_pairs.append(f"{p.upper()}_API_KEY_MONITOR={p}_mon_999999")
                specs = []
                for _ in range(4):
                    if rng.random() < 0.25:
                        specs.append("err:net")
                    else:
                        st = rng.choice([200, 401, 403, 429, 400, 500])
                        specs.append(f"ok:{st}:1:r{st}")
                emit("rotate", p, "m0", ";".join(specs), *env_pairs)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} lines to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

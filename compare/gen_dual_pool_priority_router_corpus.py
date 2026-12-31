#!/usr/bin/env python3
"""Deterministic corpus generator for dual_pool_priority_router parity testing."""
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "corpus", "dual_pool_priority_router.txt")


def main() -> int:
    rng = random.Random(20261231)
    lines: list[str] = []

    def emit(*parts: str) -> None:
        lines.append("\t".join(parts))

    # --- Section 1: scan_keys & scan_web_keys edge cases ---
    emit("scan", "GROQ_API_KEY", "GROQ_API_KEY=gsk_1234", "GROQ_API_KEY_2=gsk_5678", "GROQ_API_KEYX=gsk_bad", "GROQ_API_KEY_SHORT=abc", "GROQ_API_KEY_TRIM=  abcd  ", "GROQ_API_KEY_WS=   ", "OTHER_KEY=longenough")
    emit("scan", "CEREBRAS_API_KEY,GROQ_API_KEY", "GROQ_API_KEY_B=xxxx", "CEREBRAS_API_KEY_1=yyyy", "GROQ_API_KEY_A=zzzz", "CEREBRAS_API_KEY=wwww")
    emit("scan", "-")
    emit("scan", "EMPTY_PREFIX")
    emit("scan_web", "AI_FLEET_COOKIES_GZIP_B64,SUPREMEAI_GEMINI_COOKIES", "GEMINI_WEB_TOKEN,V0_TOKEN", "AI_FLEET_COOKIES_GZIP_B64=a", "SUPREMEAI_GEMINI_COOKIES=b", "V0_TOKEN=c")
    emit("scan_web", "AI_FLEET_COOKIES_GZIP_B64,SUPREMEAI_GEMINI_COOKIES", "AI_FLEET_COOKIES_GZIP_B64,GEMINI_WEB_TOKEN", "AI_FLEET_COOKIES_GZIP_B64=tok", "GEMINI_WEB_TOKEN=   ")
    emit("scan_web", "-", "CHATGPT_WEB_TOKEN,DEEPSEEK_WEB_TOKEN", "DEEPSEEK_WEB_TOKEN=1", "CHATGPT_WEB_TOKEN=2")
    emit("scan_web", "B1,B2", "-")

    # --- Section 2: Empty env (UB-035 keyless rank-0 ACTIVE_TOP) ---
    emit("init_env", "100.0", "10")
    emit("telemetry", "100.0")
    emit("select", "100.0", "spark")
    emit("select", "100.0", "general")
    emit("recheck", "100.0")
    emit("telemetry", "100.0")

    # --- Section 3: Empty custom model list & max_events = 0 ---
    emit("init_custom", "50.0", "0")
    emit("select", "50.0", "general")
    emit("report", "50.0", "missing", "k1", "1", "100.0", "200")
    emit("recheck", "50.0")
    emit("telemetry", "50.0")

    # --- Section 4: Default env with multi-keys, UB-034, UB-035, UB-036, rounding ---
    emit(
        "init_env",
        "1000.0",
        "12",
        "GROQ_API_KEY_1=gsk_aaaa",
        "GROQ_API_KEY_2=gsk_bbbb",
        "GROQ_API_KEY_3=gsk_cccc",
        "OPENROUTER_API_KEY=sk_or_1111",
        "OPENROUTER_API_KEY_2=sk_or_2222",
        "GEMINI_API_KEY=gem_1111",
        "AI_FLEET_COOKIES_GZIP_B64=bundle_val",
        "V0_TOKEN=v0_val",
    )
    emit("telemetry", "1000.0")

    # All task normalization branches + UB-034 rr_index advancing on skipped models
    for task in [
        "spark",
        "FAST_REPLY",
        "reasoning",
        "deep_code",
        "analyze_sql",
        "design",
        "web_ui",
        "vision",
        "general",
        "core_chat",
        "unknown_task",
        "",
        "spark",
        "spark",
        "spark",
    ]:
        emit("select", "1001.0", task)
    emit("telemetry", "1001.0")

    # Exact rounding ties-to-even + spike boundary (2499.95, 2500.0, 2500.01, 2500.05)
    emit("report", "1010.0", "api-spark", "groq_api_key_1", "1", "12.25", "200")
    emit("report", "1011.0", "api-spark", "groq_api_key_1", "1", "12.75", "200")
    emit("report", "1012.0", "api-spark", "groq_api_key_1", "1", "2499.95", "200")
    emit("report", "1013.0", "api-spark", "groq_api_key_1", "1", "2500.0", "200")
    emit("telemetry", "1013.0")
    # 2500.01 > 2500.0 triggers spike, while round(2500.01, 1) == 2500.0; UB-035 promotes to ACTIVE_TOP if rank 0
    emit("report", "1014.0", "api-spark", "groq_api_key_1", "1", "2500.01", "200")
    emit("telemetry", "1014.0")
    # Lower api-reasoning latency below api-spark so api-spark stays rank 1 as LATENCY_SPIKE
    emit("report", "1015.0", "api-reasoning", "openrouter_api_key", "1", "120.55", "200")
    emit("report", "1016.0", "api-spark", "groq_api_key_1", "1", "2500.05", "200")
    emit("telemetry", "1016.0")

    # Unknown model_id and unknown key_alias
    emit("report", "1020.0", "no-such-model", "k1", "0", "100.0", "429")
    emit("report", "1021.0", "api-spark", "no-such-key", "0", "100.0", "429")
    emit("report", "1022.0", "api-spark", "no-such-key", "1", "300.0", "200")
    emit("telemetry", "1022.0")

    # Non-200 success (201) -> falls into failure branch; 500 error -> stays healthy, logs rotated key
    emit("report", "1030.0", "api-reasoning", "openrouter_api_key", "1", "110.0", "201")
    emit("report", "1031.0", "api-reasoning", "openrouter_api_key", "0", "115.0", "500")
    emit("telemetry", "1031.0")

    # Exhaust api-reasoning keys with 429 and 402 -> failover promotion
    emit("report", "1040.0", "api-reasoning", "openrouter_api_key", "0", "80.0", "429")
    emit("telemetry", "1040.0")
    emit("report", "1041.0", "api-reasoning", "openrouter_api_key_2", "0", "90.0", "402")
    emit("telemetry", "1041.0")

    # UB-036: report success on openrouter_api_key before cooldown_until (1340.0)
    emit("report", "1100.0", "api-reasoning", "openrouter_api_key", "1", "150.0", "200")
    emit("telemetry", "1100.0")
    emit("select", "1100.0", "reasoning")
    emit("telemetry", "1339.9")
    emit("telemetry", "1340.0")
    emit("select", "1340.0", "reasoning")

    # --- Section 5: Background recheck & UB-037 mutation-during-iteration ---
    emit(
        "init_custom",
        "2000.0",
        "20",
        "m-a|p1|API|spark,general|mod-a|100.0|RATE_LIMITED|ka:KA",
        "m-b|p2|API|reasoning,general|mod-b|200.0|RATE_LIMITED|kb:KB",
        "m-c|p3|WEB|design,general|mod-c|300.0|OFFLINE|kc:KC",
        "m-d|p4|API|general|mod-d|400.0|STANDBY|kd:KD",
        "m-e|p5|WEB|spark|mod-e|500.0|LATENCY_SPIKE|ke:KE",
    )
    emit("telemetry", "2000.0")
    # Put m-a and m-b on cooldown with 403/429
    emit("report", "2000.0", "m-a", "ka", "0", "50.0", "403")
    emit("report", "2000.0", "m-b", "kb", "0", "60.0", "429")
    emit("report", "2000.0", "m-c", "kc", "0", "70.0", "429")
    emit("telemetry", "2000.0")
    # Recheck while still cooling down (only m-e has healthy key, m-a/b/c skipped)
    emit("recheck", "2100.0", "m-e=1,150.0,200,mod-e-v2")
    emit("telemetry", "2100.0")
    # Recheck at t=2300.0 when all cooldowns expire -> UB-037 in-place sort shifts elements during loop!
    emit(
        "recheck",
        "2300.0",
        "m-a=1,50.0,200,mod-a-v2",
        "m-b=1,40.0,200,empty",
        "m-c=1,30.0,200,mod-c",
        "m-e=0,3000.0,429,-",
    )
    emit("telemetry", "2300.0")
    # Second recheck to pick up any model skipped by UB-037
    emit("recheck", "2305.0", "m-a=1,45.0,200,-", "m-b=1,35.0,200,mod-b-v2", "m-c=1,25.0,200,mod-c-v2")
    emit("telemetry", "2305.0")

    # Custom router with NO general capability -> select fallback returns none
    emit(
        "init_custom",
        "3000.0",
        "3",
        "only-design|p1|WEB|design|d1|200.0|STANDBY|k1:K1,k2:K2",
        "only-spark|p2|API|spark|s1|100.0|STANDBY|k3:K3",
    )
    emit("select", "3000.0", "reasoning")
    emit("select", "3000.0", "design")
    emit("select", "3000.0", "spark")
    emit("telemetry", "3000.0")

    # --- Section 6: Randomized multi-router fuzz (600+ ops) ---
    tasks = [
        "spark", "fast", "flash", "reasoning", "deep", "analyze", "code",
        "design", "web", "vision", "ui", "general", "core", "misc", "",
    ]
    model_ids = [
        "api-spark", "api-reasoning", "api-multimodal",
        "web-speed", "web-logic", "web-architect", "ghost",
    ]
    keys_by_model = {
        "api-spark": ["groq_api_key_1", "groq_api_key_2", "cerebras_api_key"],
        "api-reasoning": ["openrouter_api_key_1", "openrouter_api_key_2"],
        "api-multimodal": ["gemini_api_key_1", "gemini_api_key_2"],
        "web-speed": ["ai_fleet_cookies_gzip_b64", "gemini_web_token"],
        "web-logic": ["ai_fleet_cookies_gzip_b64", "chatgpt_web_token"],
        "web-architect": ["ai_fleet_cookies_gzip_b64", "v0_token"],
        "ghost": ["missing"],
    }
    codes = [200, 200, 200, 201, 400, 402, 403, 429, 429, 500, 503]
    disc_choices = ["-", "-", "empty", "model-alpha", "model-beta", "qwen/qwen3-32b"]

    for r_idx in range(6):
        now = 5000.0 + r_idx * 10000.0
        max_ev = rng.choice([1, 5, 15, 50])
        env_pool = [
            "GROQ_API_KEY_1=gsk_1111",
            "GROQ_API_KEY_2=gsk_2222",
            "CEREBRAS_API_KEY=csk_3333",
            "OPENROUTER_API_KEY_1=sk_or_11",
            "OPENROUTER_API_KEY_2=sk_or_22",
            "GEMINI_API_KEY_1=gem_1111",
            "GEMINI_API_KEY_2=gem_2222",
            "AI_FLEET_COOKIES_GZIP_B64=bundle_1",
            "GEMINI_WEB_TOKEN=gw_1",
            "CHATGPT_WEB_TOKEN=cw_1",
            "V0_TOKEN=v0_1",
        ]
        chosen_env = rng.sample(env_pool, k=rng.randint(3, len(env_pool)))
        emit("init_env", f"{now:.1f}", str(max_ev), *chosen_env)

        for step in range(100):
            now += rng.choice([0.0, 0.5, 5.0, 30.0, 120.0, 300.0])
            roll = rng.random()
            if roll < 0.35:
                emit("select", f"{now:.1f}", rng.choice(tasks))
            elif roll < 0.78:
                mid = rng.choice(model_ids)
                ka = rng.choice(keys_by_model[mid])
                ok = "1" if rng.random() < 0.55 else "0"
                lat = rng.choice([
                    0.0, 45.25, 120.75, 380.0, 999.95,
                    2499.99, 2500.0, 2500.01, 2500.05, 2850.5, 4200.12,
                ])
                code = 200 if (ok == "1" and rng.random() < 0.9) else rng.choice(codes)
                emit("report", f"{now:.1f}", mid, ka, ok, f"{lat}", str(code))
            elif roll < 0.88:
                probes = []
                for mid in model_ids[:6]:
                    p_ok = "1" if rng.random() < 0.7 else "0"
                    p_lat = rng.choice([80.0, 220.5, 650.0, 2500.01, 3100.25])
                    p_code = 200 if p_ok == "1" else rng.choice([429, 403, 500])
                    p_disc = rng.choice(disc_choices)
                    probes.append(f"{mid}={p_ok},{p_lat},{p_code},{p_disc}")
                emit("recheck", f"{now:.1f}", *probes)
            else:
                emit("telemetry", f"{now:.1f}")
        emit("telemetry", f"{now:.1f}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} lines to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

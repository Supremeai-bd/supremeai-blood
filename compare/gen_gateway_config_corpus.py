"""Generate deterministic parity corpus for gateway_config."""

from __future__ import annotations

import json
import pathlib
import random

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "gateway_config.txt"

PROVIDERS = [
    "openai",
    "anthropic",
    "gemini",
    "groq",
    "openrouter",
    "mistral",
    "deepseek",
    "cerebras",
    "sambanova",
    "kilo",
    "cohere",
    "web",
]

KEY_TYPES = [
    "unified",
    "vision",
    "task-coding",
    "task-chat",
    "task-audit-lowtoken",
    "train",
]


def j(obj: object) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def fmt_env(env: dict[str, str]) -> str:
    if not env:
        return "-"
    return "\t".join(f"{k}={v}" for k, v in env.items())


def base_policy(
    chains: dict | None = None,
    default_chain: object = "auto",
    rate_limit: object = None,
    api_keys: object = None,
    schema_version: object = "gateway-routing/1",
) -> dict:
    p: dict = {"schema_version": schema_version}
    if chains is None:
        chains = {"auto": [{"provider": "groq", "model": "llama-3.1-8b-instant"}]}
    p["chains"] = chains
    if default_chain is not ...:
        p["default_chain"] = default_chain
    if rate_limit is not None:
        p["rate_limit"] = rate_limit
    if api_keys is not None:
        p["api_keys"] = api_keys
    return p


def main() -> None:
    rng = random.Random(20260405)
    lines: list[str] = []

    # 1. split_keys (15 cases)
    split_cases = [
        "",
        "   ",
        "single_key_1234",
        "'quoted_key_1234'",
        '"double_quoted_1234"',
        "k1, k2, k3",
        " 'k1' , \"k2\" ,  k3  ",
        "\"k1,k2\"",
        "'k1','k2',",
        ",a,,b,",
        "\t  'alpha' , \"beta\"\n",
        "\"'nested_1234'\"",
        "'''multi_1234'''",
        "a,b,c,d",
        "  \"  spaced_key  \"  ",
    ]
    for raw in split_cases:
        lines.append(f"split_keys\t{j(raw)}")

    # 2. has_cred (all 12 providers + edge cases + randomized)
    cred_cases: list[tuple[str, dict[str, str]]] = [
        ("web", {}),
        ("groq", {}),
        ("openai", {"OPENAI_API_KEY": "short"}),
        ("openai", {"OPENAI_API_KEY": "placeholder"}),
        ("openai", {"OPENAI_API_KEY": "changeme"}),
        ("openai", {"OPENAI_API_KEY": "undefined"}),
        ("openai", {"OPENAI_API_KEY": "xxxxxxxx"}),
        ("openai", {"OPENAI_API_KEY": "x*12345678"}),
        ("openai", {"OPENAI_API_KEY": "xxx1234567"}),
        ("openai", {"OPENAI_API_KEY": "sk_valid_secret_12345"}),
        ("openai", {"SUPREMEAI_PROVIDER_KEY_OPENAI": "sk_override_12345"}),
        ("groq", {"GROQ_API_KEYS": "bad, 'gsk_valid_second_1234'"}),
        ("groq", {"GROQ_API_KEY_2": "gsk_numbered_key_123"}),
        ("groq", {"GROQ_KEY_BACKUP": "gsk_backup_key_12345"}),
        ("groq", {"groq_api_key_lower": "gsk_lower_case_12345"}),
        ("groq", {"GROQ_API_KEY_DEPLOYMENT_MONITOR": "gsk_monitor_key_1234"}),
        ("groq", {"GROQ_API_KEY_MODEL": "gsk_model_name_12345"}),
        ("groq", {"GROQ_API_KEY_BASE_URL": "https://example.com/v1"}),
        ("groq", {"GROQ_API_KEY_URL": "https://example.com/v1"}),
        ("groq", {"GROQ_API_KEY_FOO_MONITOR": "gsk_monitor_key_1234", "GROQ_API_KEY_PROD": "gsk_prod_key_123456"}),
        ("gemini", {"GEMINI_API_KEY": "gem_valid_secret_123"}),
        ("gemini", {"GOOGLE_API_KEY": "goo_valid_secret_123"}),
        ("gemini", {"JULES_API_KEY": "jul_valid_secret_123"}),
        ("gemini", {"GOOGLE_API_KEY_2": "goo_valid_secret_222"}),
        ("gemini", {"JULES_API_KEY_ALT": "jul_valid_secret_333"}),
        ("gemini", {"GOOGLE_API_KEY_MONITOR": "goo_monitor_secret_1"}),
        ("cohere", {"COHERE_API_KEY_3": "coh_valid_secret_123"}),
        ("cohere", {"COHERE_API_KEYS": "short, coh_valid_secret_456"}),
        ("kilo", {"KILO_API_KEYS": "kilo_valid_secret_123"}),
        ("openrouter", {"OPENROUTER_API_KEYS": "or_valid_secret_1234"}),
        ("mistral", {"MISTRAL_API_KEY": "mis_valid_secret_123"}),
        ("anthropic", {"ANTHROPIC_API_KEY": "ant_valid_secret_123"}),
        ("deepseek", {"DEEPSEEK_API_KEY": "dsk_valid_secret_123"}),
        ("cerebras", {"CEREBRAS_API_KEY": "cbr_valid_secret_123"}),
        ("sambanova", {"SAMBANOVA_API_KEY": "smb_valid_secret_123"}),
        ("unknownprov", {}),
        ("unknownprov", {"UNKNOWNPROV_API_KEY_1": "unk_valid_secret_123"}),
        ("unknownprov", {"SUPREMEAI_PROVIDER_KEY_UNKNOWNPROV": "unk_valid_secret_123"}),
    ]
    for prov, env in cred_cases:
        lines.append(f"has_cred\t{prov}\t{fmt_env(env)}")

    # Randomized has_cred (40 cases)
    env_pool_templates = [
        "{P}_API_KEY",
        "{P}_API_KEYS",
        "{P}_API_KEY_2",
        "{P}_KEY_PROD",
        "{P}_API_KEY_MONITOR",
        "{P}_API_KEY_MODEL",
        "{P}_API_KEY_URL",
        "SUPREMEAI_PROVIDER_KEY_{P}",
        "OTHER_VAR",
    ]
    secret_pool = [
        "",
        "short",
        "placeholder",
        "changeme",
        "xxxxxxxx",
        "x*12345678",
        "valid_secret_key_01",
        "'valid_secret_key_02'",
        "bad, valid_secret_key_03",
        "bad, short",
    ]
    for _ in range(40):
        prov = rng.choice(PROVIDERS)
        env: dict[str, str] = {}
        for _ in range(rng.randint(0, 4)):
            p_pick = rng.choice(PROVIDERS).upper()
            tmpl = rng.choice(env_pool_templates)
            k = tmpl.format(P=p_pick)
            if rng.random() < 0.25:
                k = k.lower()
            env[k] = rng.choice(secret_pool)
        lines.append(f"has_cred\t{prov}\t{fmt_env(env)}")

    # 3. parse validation error cases (exhaustive fail-closed matrix)
    bad_policies: list[tuple[object, dict[str, str]]] = [
        # root & schema_version
        ([], {}),
        (None, {}),
        ("str", {}),
        (123, {}),
        ({}, {}),
        (base_policy(schema_version="gateway-routing/2"), {}),
        (base_policy(schema_version=None), {}),
        (base_policy(schema_version=1), {}),
        (base_policy(schema_version="it's wrong"), {}),
        # chains & endpoints
        ({"schema_version": "gateway-routing/1"}, {}),
        (base_policy(chains={}), {}),
        (base_policy(chains=[]), {}),
        (base_policy(chains={"": [{"provider": "groq", "model": "m"}]}), {}),
        (base_policy(chains={"a" * 65: [{"provider": "groq", "model": "m"}]}), {}),
        (base_policy(chains={"auto": []}), {}),
        (base_policy(chains={"auto": "not-a-list"}), {}),
        (base_policy(chains={"auto": ["not-an-obj"]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": "m", "extra": 1}]}), {}),
        (base_policy(chains={"auto": [{"provider": "perplexity", "model": "m"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "manus", "model": "m"}]}), {}),
        (base_policy(chains={"auto": [{"provider": None, "model": "m"}]}), {}),
        (base_policy(chains={"auto": [{"provider": 42, "model": "m"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": ""}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": "m" * 129}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": "bad model"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": "bad\tmodel"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": "bad\nmodel"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": "bad\rmodel"}]}), {}),
        (base_policy(chains={"auto": [{"provider": "groq", "model": 123}]}), {}),
        # default_chain
        (base_policy(chains={"fast": [{"provider": "groq", "model": "m"}]}, default_chain=...), {}),
        (base_policy(default_chain="missing"), {}),
        (base_policy(default_chain=None), {}),
        (base_policy(default_chain=123), {}),
        # global rate_limit
        ({"schema_version": "gateway-routing/1", "chains": {"auto": [{"provider": "groq", "model": "m"}]}, "rate_limit": None}, {}),
        (base_policy(rate_limit=[]), {}),
        (base_policy(rate_limit={"window_seconds": 0, "max_requests": 10}), {}),
        (base_policy(rate_limit={"window_seconds": -5, "max_requests": 10}), {}),
        (base_policy(rate_limit={"window_seconds": 86401, "max_requests": 10}), {}),
        (base_policy(rate_limit={"window_seconds": True, "max_requests": 10}), {}),
        (base_policy(rate_limit={"window_seconds": 60.0, "max_requests": 10}), {}),
        (base_policy(rate_limit={"window_seconds": "60", "max_requests": 10}), {}),
        (base_policy(rate_limit={"window_seconds": 60, "max_requests": 0}), {}),
        (base_policy(rate_limit={"window_seconds": 60, "max_requests": -1}), {}),
        (base_policy(rate_limit={"window_seconds": 60, "max_requests": 100001}), {}),
        (base_policy(rate_limit={"window_seconds": 60, "max_requests": False}), {}),
        (base_policy(rate_limit={"window_seconds": 60, "max_requests": 10.5}), {}),
        # api_keys errors
        ({"schema_version": "gateway-routing/1", "chains": {"auto": [{"provider": "groq", "model": "m"}]}, "api_keys": None}, {}),
        (base_policy(api_keys=[]), {}),
        (base_policy(api_keys={"bad-prefix-1234567890": {"owner": "a", "scopes": ["chat"]}}), {}),
        (base_policy(api_keys={"supremeai-key-12345": {"owner": "a", "scopes": ["chat"]}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": "not-obj"}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"scopes": ["chat"]}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "secret": "nope"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": []}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": "chat"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["admin"]}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": [123]}}), {}),
        # per-key rate_limit errors
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": []}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"bogus": 1}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"max_requests": 0}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"max_requests": 100001}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"max_requests": True}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"max_requests": 5.0}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"window_seconds": 0}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"window_seconds": 100001}}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "rate_limit": {"window_seconds": False}}}), {}),
        # key_type errors
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "key_type": ""}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "key_type": " unified"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "key_type": "unified "}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "key_type": 123}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "key_type": "no-such-type"}}), {}),
        # env name errors & duplicate collision
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "env": "WRONG_NAME"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "env": "SUPREMEAI_API_KEY_"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "env": "SUPREMEAI_API_KEY_low"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "env": "SUPREMEAI_API_KEY_BAD-HYPHEN"}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "a", "scopes": ["chat"], "env": 123}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "", "scopes": ["chat"]}}), {}),
        (base_policy(api_keys={"supremeai-key-123456": {"owner": "bad owner", "scopes": ["chat"]}}), {}),
        (base_policy(api_keys={
            "supremeai-key-first-000001": {"owner": "same-owner", "scopes": ["chat"]},
            "supremeai-key-secnd-000002": {"owner": "same_owner", "scopes": ["models"]},
        }), {}),
        (base_policy(api_keys={
            "supremeai-key-first-000001": {"owner": "alpha", "scopes": ["chat"], "env": "SUPREMEAI_API_KEY_SHARED"},
            "supremeai-key-secnd-000002": {"owner": "shared", "scopes": ["models"]},
        }), {}),
    ]
    for pol, env in bad_policies:
        lines.append(f"parse\t{j(pol)}\t{fmt_env(env)}")

    # 4. Valid boundary & UB-046..UB-049 edge cases
    valid_edge_cases: list[tuple[dict, dict[str, str]]] = [
        # Minimal valid policy (defaults for default_chain, rate_limit, api_keys)
        ({"schema_version": "gateway-routing/1", "chains": {"auto": [{"provider": "web", "model": "web-1"}]}}, {}),
        # Boundary lengths: 64-char chain name, 128-char model name, 86400 window, 100000 max_req
        (base_policy(
            chains={"c" * 64: [{"provider": "openai", "model": "m" * 128}]},
            default_chain="c" * 64,
            rate_limit={"window_seconds": 86400, "max_requests": 100000},
        ), {"OPENAI_API_KEY": "sk_valid_secret_12345"}),
        # UB-046: owner=None, owner="", owner=123, owner=True
        (base_policy(api_keys={
            "supremeai-key-ub046-000001": {"owner": None, "scopes": ["chat"]},
            "supremeai-key-ub046-000002": {"owner": "", "scopes": ["models"], "env": "SUPREMEAI_API_KEY_EMPTY"},
            "supremeai-key-ub046-000003": {"owner": 123, "scopes": ["chat", "chat"]},
            "supremeai-key-ub046-000004": {"owner": True, "scopes": ["models", "chat"]},
        }), {
            "SUPREMEAI_API_KEY_NONE": "s1",
            "SUPREMEAI_API_KEY_EMPTY": "s2",
            "SUPREMEAI_API_KEY_123": "s3",
            "SUPREMEAI_API_KEY_TRUE": "s4",
        }),
        # UB-047: falsy env ("", False, 0, [], {}) falls back to owner-derived
        (base_policy(api_keys={
            "supremeai-key-ub047-000001": {"owner": "d1", "scopes": ["chat"], "env": ""},
            "supremeai-key-ub047-000002": {"owner": "d2", "scopes": ["chat"], "env": False},
            "supremeai-key-ub047-000003": {"owner": "d3", "scopes": ["chat"], "env": 0},
            "supremeai-key-ub047-000004": {"owner": "d4", "scopes": ["chat"], "env": []},
            "supremeai-key-ub047-000005": {"owner": "d5", "scopes": ["chat"], "env": {}},
        }), {
            "SUPREMEAI_API_KEY_D1": "s1",
            "SUPREMEAI_API_KEY_D2": "s2",
            "SUPREMEAI_API_KEY_D3": "s3",
            "SUPREMEAI_API_KEY_D4": "s4",
            "SUPREMEAI_API_KEY_D5": "s5",
        }),
        # UB-048: empty string secret accepted, missing env skipped
        (base_policy(api_keys={
            "supremeai-key-ub048-000001": {"owner": "empty", "scopes": ["chat"]},
            "supremeai-key-ub048-000002": {"owner": "missing", "scopes": ["chat"]},
        }), {"SUPREMEAI_API_KEY_EMPTY": ""}),
        # UB-048b: per-key window_seconds 90000 (> 86400 global cap) accepted, rate_limit with null values accepted
        (base_policy(api_keys={
            "supremeai-key-ub048-000003": {"owner": "bigwin", "scopes": ["chat"], "rate_limit": {"window_seconds": 90000}},
            "supremeai-key-ub048-000004": {"owner": "nullrl", "scopes": ["chat"], "key_type": "train", "rate_limit": {"max_requests": None}},
        }), {"SUPREMEAI_API_KEY_BIGWIN": "s1", "SUPREMEAI_API_KEY_NULLRL": "s2"}),
        # All 6 key_types + UB-049 partial rate_limit override on train
        (base_policy(api_keys={
            f"supremeai-key-kt000-00000{i}": {"owner": f"u{i}", "scopes": ["chat", "models"], "key_type": kt}
            for i, kt in enumerate(KEY_TYPES)
        } | {
            "supremeai-key-kt000-000099": {"owner": "tr-ovr", "scopes": ["chat"], "key_type": "train", "rate_limit": {"max_requests": 10}},
            "supremeai-key-kt000-000098": {"owner": "tr-both", "scopes": ["models"], "key_type": "train", "rate_limit": {"max_requests": 5, "window_seconds": 7200}},
        }), {
            **{f"SUPREMEAI_API_KEY_U{i}": f"sec{i}" for i in range(len(KEY_TYPES))},
            "SUPREMEAI_API_KEY_TR_OVR": "sec99",
            "SUPREMEAI_API_KEY_TR_BOTH": "sec98",
        }),
    ]
    for pol, env in valid_edge_cases:
        lines.append(f"parse\t{j(pol)}\t{fmt_env(env)}")

    # 5. Randomized valid multi-chain policies with credentials filtering & api_keys (180 cases)
    models_pool = [
        "llama-3.1-8b-instant",
        "gpt-4o-mini",
        "claude-sonnet-4-5",
        "gemini-2.5-flash",
        "meta/llama-3.3-70b",
        "deepseek/deepseek-r1",
        "mistral-large",
        "web-relay",
        "a/b/c-model",
    ]
    for idx in range(180):
        n_chains = rng.randint(1, 4)
        chain_names = ["auto"] + [f"tier-{k}" for k in range(1, n_chains)]
        rng.shuffle(chain_names)
        chains: dict[str, list[dict[str, str]]] = {}
        for cname in chain_names:
            eps = []
            for _ in range(rng.randint(1, 5)):
                eps.append({"provider": rng.choice(PROVIDERS), "model": rng.choice(models_pool)})
            chains[cname] = eps
        def_ch = rng.choice(chain_names)
        rl = {"window_seconds": rng.choice([1, 30, 60, 3600, 86400]), "max_requests": rng.choice([1, 10, 100, 5000])}
        env: dict[str, str] = {}
        # Give credentials to a random subset of providers
        for p in PROVIDERS:
            if p != "web" and rng.random() < 0.35:
                if rng.random() < 0.5:
                    env[f"{p.upper()}_API_KEY"] = rng.choice(["valid_key_1234567", "short", "placeholder"])
                else:
                    env[f"{p.upper()}_API_KEY_2"] = "valid_key_9876543"
        api_keys: dict[str, dict] = {}
        for k_i in range(rng.randint(0, 3)):
            kid = f"supremeai-key-r{idx:03d}-0000{k_i}"
            owner = f"client-{idx}-{k_i}"
            meta: dict = {
                "owner": owner,
                "scopes": rng.choice([["chat"], ["models"], ["chat", "models"], ["models", "chat"]]),
            }
            if rng.random() < 0.4:
                meta["key_type"] = rng.choice(KEY_TYPES)
            if rng.random() < 0.3:
                rl_sub: dict = {}
                if rng.random() < 0.7:
                    rl_sub["max_requests"] = rng.choice([5, 50, 500])
                if rng.random() < 0.5 or not rl_sub:
                    rl_sub["window_seconds"] = rng.choice([10, 60, 90000])
                meta["rate_limit"] = rl_sub
            if rng.random() < 0.3:
                ename = f"SUPREMEAI_API_KEY_CUSTOM_{idx}_{k_i}"
                meta["env"] = ename
            else:
                ename = f"SUPREMEAI_API_KEY_{owner.upper().replace('-', '_')}"
            if rng.random() < 0.65:
                env[ename] = rng.choice(["tok_secret_xyz", ""])
            api_keys[kid] = meta
        pol = base_policy(chains=chains, default_chain=def_ch, rate_limit=rl, api_keys=api_keys)
        lines.append(f"parse\t{j(pol)}\t{fmt_env(env)}")

    # 6. chain_for cases (80 cases: auto, named, bare, slashed, multi-slash, reordered, unknown, post-filter)
    cf_policy = base_policy(
        chains={
            "fast": [
                {"provider": "groq", "model": "llama-3.1-8b-instant"},
                {"provider": "openrouter", "model": "meta/llama-3.3-70b"},
                {"provider": "openai", "model": "gpt-4o-mini"},
            ],
            "deep": [
                {"provider": "anthropic", "model": "claude-sonnet-4-5"},
                {"provider": "openrouter", "model": "org/sub/deep-v1"},
                {"provider": "web", "model": "web-default"},
            ],
            "auto": [
                {"provider": "mistral", "model": "mistral-large"},
            ],
        },
        default_chain="fast",
    )
    cf_queries = [
        ("auto", {}),
        ("fast", {}),
        ("deep", {}),
        ("llama-3.1-8b-instant", {}),
        ("meta/llama-3.3-70b", {}),
        ("llama-3.3-70b", {}),
        ("gpt-4o-mini", {}),
        ("claude-sonnet-4-5", {}),
        ("org/sub/deep-v1", {}),
        ("sub/deep-v1", {}),
        ("deep-v1", {}),  # split("/", 1)[-1] is "sub/deep-v1", NOT "deep-v1" -> ConfigError!
        ("web-default", {}),
        ("unknown-model", {}),
        ("", {}),
        # With credentials filtering: groq + anthropic credentialed, openai/openrouter dropped!
        ("auto", {"GROQ_API_KEY": "gsk_valid_secret_1234", "ANTHROPIC_API_KEY": "ant_valid_secret_1234"}),
        ("gpt-4o-mini", {"GROQ_API_KEY": "gsk_valid_secret_1234"}),  # filtered out!
        ("deep", {"ANTHROPIC_API_KEY": "ant_valid_secret_1234"}),    # anthropic + web kept, openrouter skipped!
        ("web-default", {"ANTHROPIC_API_KEY": "ant_valid_secret_1234"}),
        ("org/sub/deep-v1", {"ANTHROPIC_API_KEY": "ant_valid_secret_1234"}),  # filtered out!
        ("mistral-large", {}),
    ]
    for model_q, env in cf_queries:
        lines.append(f"chain_for\t{j(cf_policy)}\t{model_q}\t{fmt_env(env)}")

    # Randomized chain_for (60 cases)
    for _ in range(60):
        c1_eps = [{"provider": rng.choice(PROVIDERS), "model": rng.choice(models_pool)} for _ in range(rng.randint(1, 4))]
        c2_eps = [{"provider": rng.choice(PROVIDERS), "model": rng.choice(models_pool)} for _ in range(rng.randint(1, 4))]
        pol = base_policy(
            chains={"primary": c1_eps, "secondary": c2_eps},
            default_chain=rng.choice(["primary", "secondary"]),
        )
        env = {}
        for p in PROVIDERS:
            if p != "web" and rng.random() < 0.4:
                env[f"{p.upper()}_API_KEY"] = "valid_secret_token_99"
        q = rng.choice(["auto", "primary", "secondary", "unknown-x", "llama-3.3-70b", "deepseek-r1", "b/c-model", "c-model"] + models_pool)
        lines.append(f"chain_for\t{j(pol)}\t{q}\t{fmt_env(env)}")

    # 7. canonical fixture across 10 env combos
    canon_envs: list[dict[str, str]] = [
        {},
        {"GROQ_API_KEY": "gsk_valid_secret_1234"},
        {"OPENAI_API_KEY": "sk_valid_secret_12345", "ANTHROPIC_API_KEY": "ant_valid_secret_1234"},
        {"GROQ_API_KEY": "gsk_valid_secret_1234", "SUPREMEAI_API_KEY_PYTEST": "p1"},
        {"SUPREMEAI_API_KEY_PYTEST": "", "SUPREMEAI_API_KEY_READONLY": "r1"},
        {"GROQ_API_KEY": "short", "OPENAI_API_KEY": "placeholder", "ANTHROPIC_API_KEY": "ant_valid_secret_1234"},
        {"SUPREMEAI_PROVIDER_KEY_GROQ": "gsk_override_123456", "SUPREMEAI_API_KEY_READONLY": "r2"},
        {"GROQ_API_KEY_MONITOR": "gsk_mon_secret_12345"},
        {"GROQ_API_KEY_2": "gsk_num2_secret_1234", "OPENAI_API_KEY": "sk_valid_secret_12345", "ANTHROPIC_API_KEY": "ant_valid_secret_1234", "SUPREMEAI_API_KEY_PYTEST": "p1", "SUPREMEAI_API_KEY_READONLY": "r1"},
        {"OPENAI_KEY_BACKUP": "sk_backup_secret_123"},
    ]
    for env in canon_envs:
        lines.append(f"canonical\t{fmt_env(env)}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} lines to {OUT}")


if __name__ == "__main__":
    main()

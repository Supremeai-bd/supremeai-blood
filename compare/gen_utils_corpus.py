#!/usr/bin/env python3
"""Generates compare/corpus/utils.txt: operations for the utils ports (api_key_resolver, client_ip).

Deterministic (fixed seed). Values use ASCII only and avoid TAB, comma, "|" and "-" so the Python strip() and
Blood trim() agree and the TAB/comma/pipe formats stay unambiguous.
"""
import random
import sys

SEED = 20261230
N = 1200
rng = random.Random(SEED)

BASES = ["GEMINI_API_KEY", "GROQ_API_KEY", "SUPREMEAI_API_KEY", "GITHUB_MODELS_API_KEY"]
ALIAS_POOL = ["GROQ_API_KEYS", "GOOGLE_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"]
NAME_POOL = BASES + ["GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_12", "GEMINI_API_KEY_13",
                     "GROQ_API_KEY_3", "SUPREMEAI_API_KEY_1", "SUPREMEAI_LLM_ENDPOINT", "SUPREMEAI_CORE_URL",
                     "GOOGLE_API_KEY", "GROQ_API_KEYS", "GROQ_API_KEYS_1"]
VALUE_POOL = ["k1", "k2", "k3", "  k4  ", "", "   ", "dup", "dup", "k5", "key-with-dash", "abc123",
              "https://core.example.com/", "https://llm.example.com/v1", "http://x.test", "/", "x"]
MAXN_POOL = [-1, 0, 1, 2, 3, 12, 13, 14]
IP_PEERS = ["10.0.0.1", "192.168.1.9", "-", "::1"]
IP_XFF = ["1.2.3.4", "1.2.3.4, 5.6.7.8", "a, b, c, d", " 9.9.9.9 ", "", "-", "x,,y", "  ,  ", "p, q"]
TRUSTED_POOL = [0, 1, 2, 3, 4]


def pick(pool):
    return pool[rng.randrange(len(pool))]


ENV_NAMES = ["ENV", "TESTING", "ADMIN_AUTHORIZED", "AUTOFIX_AUTHORIZED", "SUPABASE_URL",
             "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_KEY", "DATABASE_URL"]
ENV_VALUES = ["production", "Production", "staging", "test", "TRUE", "True", "1", "yes", "no", "0", "",
              "  true  ", "   ", "  production", "https://x.supabase.co//", "https://x.supabase.co/",
              " svc-key ", "postgres://u@h/db", " postgres://u@h/db ", " x/ ", "/"]


def env_op_line():
    r = rng.random()
    if r < 0.30:
        return f"set\t{pick(ENV_NAMES)}\t{pick(ENV_VALUES)}"
    if r < 0.36:
        return f"unset\t{pick(ENV_NAMES)}"
    if r < 0.44:
        return f"pytest\t{rng.randrange(2)}"
    if r < 0.52:
        return f"settings\t{rng.randrange(2)}\t{rng.randrange(2)}"
    if r < 0.62:
        return "is_test"
    if r < 0.72:
        return "is_admin"
    if r < 0.80:
        return "is_autofix"
    if r < 0.88:
        return "supa_url"
    if r < 0.94:
        return "supa_key"
    return "db_url"


PLAT_NAMES = ["RENDER_EXTERNAL_HOSTNAME", "RENDER_SERVICE_ID", "RENDER_ENV", "RENDER_REGION", "VERCEL",
              "VERCEL_URL", "VERCEL_ENV", "VERCEL_REGION", "FIREBASE_CONFIG", "GCLOUD_PROJECT",
              "FUNCTIONS_EMULATOR", "CI", "GITHUB_ACTIONS", "RUNNER_NAME", "ENV"]
PLAT_VALUES = ["", "1", "true", "false", "production", "staging", "app.onrender.com", "srv-1", "my-app.vercel.app",
               "us-east", "dev", "  ", "x", "TRUE"]
PLAT_HOSTS = ["host-a", "box.local", "build-7"]


def plat_op_line():
    r = rng.random()
    if r < 0.3:
        return f"set\t{pick(PLAT_NAMES)}\t{pick(PLAT_VALUES)}"
    if r < 0.4:
        return f"unset\t{pick(PLAT_NAMES)}"
    return f"plat\t{rng.randrange(2)}\t{pick(PLAT_HOSTS)}"


MODEL_RAW = ["gpt-4", "gpt-4o", "gpt-4o-mini", "gpt-4o-mini-2024-07-18", "gpt-4-turbo", "gpt-4-turbo-preview",
             "gpt-3.5-turbo", "claude-3.5", "claude-3-5-sonnet", "claude-3-5-sonnet-20241022", "claude-3-5-haiku",
             "claude-3-opus", "claude-3", "gemini-1.5-pro", "gemini-2.0-flash", "gemini-2.0-flash-exp", "gemini-pro",
             "gemini", "deepseek-chat", "deepseek-coder", "llama3-70b-groq", "llama", "mistral", "GPT-4O", " gpt-4o ",
             "c", "g", "gpt", "unknown-model", "foo", "", "   ", "llama-3-70b-x", "Mistral-Large"]
PROVIDER_RAW = ["openai", "OpenAI", " anthropic ", "gemini", "google", "groq", "together", "togetherai", "azure-openai",
                "ollama", "mistral-large", "metaplex", "meta-llama", "unknown", "", "   ", "claude", "deepseek-ai",
                "x", "GOOGLE"]


def brand_op_line():
    r = rng.random()
    if r < 0.5:
        return f"model\t{pick(MODEL_RAW + ['-'])}"
    return f"provider\t{pick(PROVIDER_RAW + ['-'])}"


def _canon(x):
    return repr(float(x))


def time_op_line():
    r = rng.random()
    if r < 0.2:
        return f"clock\t{rng.choice([0, 1, 86399, 86400, 951782400, 1798675199, 1798675200, 2000000000, 4102444800])}\t{rng.choice([0, 0, 1, 500000, 999999])}"
    if r < 0.3:
        return "iso"
    if r < 0.36:
        return "ts"
    if r < 0.42:
        return "now_tu"
    if r < 0.5:
        return f"expiry\t{rng.randint(0, 120)}\t{rng.randint(0, 120)}\t{rng.randint(0, 48)}"
    if r < 0.55:
        return "ensure"
    if r < 0.62:
        return "reset"
    if r < 0.8:
        prov = pick(["openai", "groq", "gemini", "-x"])
        model = pick(["gpt-4o", "llama", "m"])
        err = pick(["-", "timeout", "rate limit"])
        return "rec\t" + "\t".join([prov, model, str(rng.randint(0, 5000)), _canon(rng.choice([0, 0.5, 0.0125, 3.0])),
                                     _canon(rng.choice([12.5, 0, 1200.0])), _canon(rng.choice([1798675200.0, 0.0, 1.5])),
                                     rng.choice(["0", "1"]), err])
    return f"recent\t{rng.choice([-5, -2, -1, 0, 1, 2, 3, 100])}"


def apierr_op_line():
    name = pick(["ValueError", "TimeoutError", "HTTPStatusError", "ConnectError", "RuntimeError"])
    status = pick(["401", "403", "404", "429", "500", "502", "200", "0", "-"])
    return f"apierr\t{name}\t{status}"


def op_line():
    if rng.random() < 0.05:
        return apierr_op_line()
    if rng.random() < 0.12:
        return time_op_line()
    if rng.random() < 0.12:
        return brand_op_line()
    if rng.random() < 0.25:
        return plat_op_line()
    if rng.random() < 0.4:
        return env_op_line()
    r = rng.random()
    if r < 0.25:
        name = pick(NAME_POOL)
        return f"set\t{name}\t{pick(VALUE_POOL)}"
    if r < 0.32:
        return f"unset\t{pick(NAME_POOL)}"
    if r < 0.45:
        return f"iter\t{pick(BASES + ALIAS_POOL)}\t{pick(MAXN_POOL)}"
    if r < 0.55:
        return f"resolve\t{pick(BASES + ALIAS_POOL)}\t{pick(MAXN_POOL)}"
    if r < 0.67:
        k = rng.randrange(0, 3)
        aliases = ",".join(pick(ALIAS_POOL) for _ in range(k)) if k else "-"
        return f"iter_alias\t{pick(BASES)}\t{aliases}\t{pick(MAXN_POOL)}"
    if r < 0.77:
        k = rng.randrange(0, 3)
        aliases = ",".join(pick(ALIAS_POOL) for _ in range(k)) if k else "-"
        return f"resolve_alias\t{pick(BASES)}\t{aliases}\t{pick(MAXN_POOL)}"
    if r < 0.87:
        return f"route\t{pick(MAXN_POOL)}"
    return f"ip\t{pick(IP_PEERS)}\t{pick(IP_XFF)}\t{pick(TRUSTED_POOL)}"


def main():
    # Fixed prefix: a route check for every environment shape, then random ops.
    ops = [
        "route\t12",
        "set\tSUPREMEAI_API_KEY\tt1",
        "route\t12",
        "set\tSUPREMEAI_CORE_URL\thttps://core.example.com/",
        "route\t12",
        "set\tSUPREMEAI_LLM_ENDPOINT\thttps://llm.example.com/v1",
        "route\t12",
        "unset\tSUPREMEAI_LLM_ENDPOINT",
        "unset\tSUPREMEAI_CORE_URL",
        "unset\tSUPREMEAI_API_KEY",
        "ip\t10.0.0.1\t1.2.3.4, 5.6.7.8\t1",
        "ip\t10.0.0.1\t1.2.3.4, 5.6.7.8\t0",
        "ip\t10.0.0.1\t1.2.3.4\t2",
        "ip\t-\t1.2.3.4, 5.6.7.8\t1",
        "ip\t10.0.0.1\t-\t1",
    ]
    ops += [
        "pytest\t0", "settings\t0\t0", "is_test", "is_admin", "is_autofix", "supa_url", "supa_key", "db_url",
        "set\tENV\tproduction", "is_test", "pytest\t1", "set\tENV\ttest", "is_test", "unset\tENV", "is_test",
        "pytest\t0", "set\tADMIN_AUTHORIZED\tyes", "is_admin", "set\tADMIN_AUTHORIZED\t", "is_admin",
        "settings\t1\t0", "is_admin", "is_autofix", "unset\tADMIN_AUTHORIZED", "is_admin",
        "set\tSUPABASE_URL\t   ", "supa_url", "set\tSUPABASE_URL\t https://a.b/ ", "supa_url",
        "set\tSUPABASE_SERVICE_ROLE_KEY\t  ", "set\tSUPABASE_SERVICE_KEY\t legacy ", "supa_key",
        "set\tDATABASE_URL\t  postgres://h/d  ", "db_url",
    ]
    ops += [op_line() for _ in range(N)]
    sys.stdout.write("\n".join(ops) + "\n")


if __name__ == "__main__":
    main()

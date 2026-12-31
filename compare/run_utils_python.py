#!/usr/bin/env python3
"""Reference side of the utils parity harness (upstream apps/core/utils, unchanged copies in reference/python/utils).

Runs the real upstream `api_key_resolver` and `client_ip` functions on the operation script read from stdin.
- `os.environ` is the real process environment; `set`/`unset` ops change it.
- `client_ip._trusted_proxy_count` is the one stub: upstream reads env and `core.config.settings`; the Blood port
  takes the count as an argument, so the driver sets it per op. Everything else in `get_client_ip` is real.
- The request is a stub: `client.host` (or None) and a case-insensitive header lookup.
"""
import importlib.util
import os
import socket
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "reference", "python", "utils")


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REF, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # upstream environment.py reads sys.modules[__name__] at import time
    spec.loader.exec_module(mod)
    return mod


# core.config.settings: the only import environment.py needs. The flags are set per op.
_settings = types.SimpleNamespace(admin_authorized=False, autofix_authorized=False)
_core = types.ModuleType("core")
_core_config = types.ModuleType("core.config")
_core_config.settings = _settings
_core.config = _core_config
_core_services = types.ModuleType("core.services")
_config_service = types.ModuleType("core.services.config_service")
_config_service.ConfigService = object  # only sync_from_db uses it (out of slice)
_core.services = _core_services
_core_services.config_service = _config_service
sys.modules["core"] = _core
sys.modules["core.config"] = _core_config
sys.modules["core.services"] = _core_services
sys.modules["core.services.config_service"] = _config_service

# platform_detect reads the filesystem (/.dockerenv) and the hostname. Both are set per op.
_platform_state = {"docker": False, "host": "host-a"}
_real_exists = os.path.exists
os.path.exists = lambda p: _platform_state["docker"] if p == "/.dockerenv" else _real_exists(p)
socket.gethostname = lambda: _platform_state["host"]

api_key_resolver = load("api_key_resolver")
client_ip = load("client_ip")
environment = load("environment")
platform_detect = load("platform_detect")
branding = load("branding")


class _Client:
    def __init__(self, host):
        self.host = host


class _Headers:
    def __init__(self, xff):
        self._h = {} if xff is None else {"x-forwarded-for": xff}

    def get(self, key, default=None):
        return self._h.get(key.lower(), default)


class _Request:
    def __init__(self, peer, xff):
        self.client = None if peer is None else _Client(peer)
        self.headers = _Headers(xff)


def dash(v):
    return None if v == "-" else v


def alias_list(v):
    return [] if v == "-" else v.split(",")


def pairs_text(pairs):
    if not pairs:
        return "pairs=none"
    return "pairs=" + ",".join(f"{n}={v}" for n, v in pairs)


def val_text(v):
    return "val=none" if v is None else f"val={v}"


def run_op(line):
    f = line.split("\t")
    op = f[0]
    if op == "set":
        os.environ[f[1]] = f[2]
        return "set"
    if op == "unset":
        os.environ.pop(f[1], None)
        return "unset"
    if op == "iter":
        return pairs_text(api_key_resolver.iter_numbered_keys(f[1], int(f[2])))
    if op == "resolve":
        return val_text(api_key_resolver.resolve_numbered_key(f[1], int(f[2])))
    if op == "iter_alias":
        return pairs_text(api_key_resolver.iter_key_with_aliases(f[1], alias_list(f[2]), int(f[3])))
    if op == "resolve_alias":
        return val_text(api_key_resolver.resolve_key_with_aliases(f[1], alias_list(f[2]), int(f[3])))
    if op == "route":
        r = api_key_resolver.unified_llm_route(int(f[1]))
        return "route=none" if r is None else f"route={r[0]}|{r[1]}"
    if op == "ip":
        client_ip._trusted_proxy_count = lambda n=int(f[3]): n
        ip = client_ip.get_client_ip(_Request(dash(f[1]), dash(f[2])))
        return f"ip={ip}"
    if op == "pytest":
        if f[1] == "1":
            sys.modules["pytest"] = types.ModuleType("pytest")  # only the presence matters upstream
        else:
            sys.modules.pop("pytest", None)
        return "pytest"
    if op == "settings":
        _settings.admin_authorized = f[1] == "1"
        _settings.autofix_authorized = f[2] == "1"
        return "settings"
    if op == "is_test":
        return "bool=" + ("true" if environment.is_test_environment() else "false")
    if op == "is_admin":
        return "bool=" + ("true" if environment.is_admin_authorized() else "false")
    if op == "is_autofix":
        return "bool=" + ("true" if environment.is_autofix_authorized() else "false")
    if op == "supa_url":
        return "str=" + environment.supabase_url()
    if op == "supa_key":
        return "str=" + environment.supabase_service_key()
    if op == "db_url":
        return "str=" + environment.database_url()
    if op == "model":
        return "model=" + branding.get_model_display_name(dash(f[1]))
    if op == "provider":
        return "provider=" + branding.get_provider_display_name(dash(f[1]))
    if op == "plat":
        _platform_state["docker"] = f[1] == "1"
        _platform_state["host"] = f[2]
        return plat_text(platform_detect.detect_platform())
    return "err"


def plat_text(p):
    region = "-" if p.region is None else p.region
    url = "-" if p.external_url is None else p.external_url
    feats = ",".join(f"{k}={'true' if v else 'false'}" for k, v in p.features.items())
    prod = "true" if p.is_production else "false"
    ext = "true" if p.has_external_url else "false"
    return f"plat={p.platform.value}|prod={prod}|host={p.hostname}|region={region}|ext={ext}|url={url}|feat={feats}"


def main():
    # The operation script is the only source of environment. An inherited CI environment (CI=true,
    # GITHUB_ACTIONS=true, RUNNER_NAME, ...) would otherwise change platform_detect's answer on the Python side only.
    os.environ.clear()
    for raw in sys.stdin.read().split("\n"):
        if raw == "":
            continue
        sys.stdout.write(run_op(raw) + "\n")


if __name__ == "__main__":
    main()

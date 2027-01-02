#!/usr/bin/env python3
"""Reference Python runner for C1a core_url_and_secret_policy parity suite."""
from __future__ import annotations

import enum
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CP = ROOT / "reference" / "python" / "core_pkg"


class _DummyLogger:
    def info(self, *a, **kw): pass
    def warning(self, *a, **kw): pass
    def error(self, *a, **kw): pass
    def debug(self, *a, **kw): pass


def _load():
    for pkg in ("core", "core.monitoring", "core.errors"):
        m = types.ModuleType(pkg)
        m.__path__ = []
        sys.modules[pkg] = m
    lc = types.ModuleType("core.monitoring.logging_config")
    lc.logger = _DummyLogger()
    sys.modules["core.monitoring.logging_config"] = lc

    def _imp(name, path):
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    up = _imp("core.url_policy", CP / "url_policy.py")
    sp = _imp("core.secret_policy", CP / "secret_policy.py")
    wlp = _imp("core.web_learning_policy", CP / "web_learning_policy.py")
    eg = _imp("core.enum_guard", CP / "enum_guard.py")
    fp = _imp("core.errors.fingerprint", CP / "errors" / "fingerprint.py")
    return up, sp, wlp, eg, fp


class Risk(enum.Enum):
    LOW = "low"
    HIGH = "high_risk"


def _dump(o) -> str:
    return json.dumps(o, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    up, sp, wlp, eg, fp = _load()
    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]

        if op == "ip_blocked":
            out.append(_dump({"blocked": bool(up.ip_is_blocked(req.get("ip", "")))}))

        elif op == "host_blocked":
            h = req.get("host", "")
            out.append(_dump({"blocked": bool(up.host_literal_is_blocked(h)), "normalized": up.normalize_host(h)}))

        elif op == "scheme_allowed":
            out.append(_dump({"allowed": bool(up.scheme_is_allowed(req.get("scheme", "")))}))

        elif op == "parse_url":
            try:
                p = up.parse_url(req.get("url", ""))
                if p is None:
                    out.append(_dump({"host": "", "port": None, "raises_value_error": False, "scheme": "", "valid": False}))
                else:
                    out.append(_dump({"host": p[1], "port": p[2], "raises_value_error": False, "scheme": p[0], "valid": True}))
            except ValueError:
                out.append(_dump({"host": "", "port": None, "raises_value_error": True, "scheme": "", "valid": False}))

        elif op == "jwt_secret":
            for k in ("SUPREMEAI_JWT_SECRET", "JWT_SECRET", "SUPABASE_SERVICE_ROLE_KEY"):
                os.environ.pop(k, None)
            if req.get("canonical"):
                os.environ["SUPREMEAI_JWT_SECRET"] = req["canonical"]
            if req.get("legacy"):
                os.environ["JWT_SECRET"] = req["legacy"]
            if req.get("supabase"):
                os.environ["SUPABASE_SERVICE_ROLE_KEY"] = req["supabase"]
            warned = False
            orig_warn = sp._logger.warning
            def _cap(*a, **kw):
                nonlocal warned
                warned = True
            sp._logger.warning = _cap
            try:
                sec = sp.resolve_jwt_secret_env()
            finally:
                sp._logger.warning = orig_warn
                for k in ("SUPREMEAI_JWT_SECRET", "JWT_SECRET", "SUPABASE_SERVICE_ROLE_KEY"):
                    os.environ.pop(k, None)
            out.append(_dump({"deprecated": warned, "secret": sec}))

        elif op == "web_learning":
            for k in ("WEB_LEARNING_ALLOW", "WEB_LEARNING_BLOCK", "WEB_LEARNING_STRICT"):
                os.environ.pop(k, None)
            if "env_allow" in req:
                os.environ["WEB_LEARNING_ALLOW"] = req["env_allow"]
            if "env_block" in req:
                os.environ["WEB_LEARNING_BLOCK"] = req["env_block"]
            if "env_strict" in req:
                os.environ["WEB_LEARNING_STRICT"] = req["env_strict"]
            try:
                pol = wlp.load_policy()
                ev = pol.evaluate(req.get("host", ""))
            finally:
                for k in ("WEB_LEARNING_ALLOW", "WEB_LEARNING_BLOCK", "WEB_LEARNING_STRICT"):
                    os.environ.pop(k, None)
            out.append(_dump({"allowed": bool(ev["allowed"]), "blocked": bool(ev["blocked"]), "host": ev["host"]}))

        elif op == "enum_guard":
            val = req.get("value", "") if req.get("is_str", True) else int(req.get("value", "0"))
            ctx = req.get("context", "General")
            if req.get("fallback"):
                m = eg.EnumGuard.safe_fallback(Risk, val, Risk.LOW, ctx)
                out.append(_dump({"error": "", "member_name": m.name, "member_value": m.value, "ok": True}))
            else:
                try:
                    m = eg.EnumGuard.validate_and_parse(Risk, val, ctx)
                    out.append(_dump({"error": "", "member_name": m.name, "member_value": m.value, "ok": True}))
                except eg.EnumGuardError as exc:
                    out.append(_dump({"error": str(exc), "member_name": "", "member_value": "", "ok": False}))

        elif op == "fingerprint":
            msg = req.get("msg", "")
            norm = fp._normalize_message(msg)
            exc_type = req.get("exc_type", "ValueError")
            mod = req.get("module", "unknown")
            fn = req.get("func", "unknown")
            import hashlib
            digest = hashlib.sha256(f"{exc_type}:{mod}:{fn}:{norm}".encode("utf-8")).hexdigest()
            # Also verify make_fingerprint matches when no traceback is attached (module=unknown, func=unknown)
            if mod == "unknown" and fn == "unknown" and exc_type == "ValueError":
                assert fp.make_fingerprint(ValueError(msg)) == digest
            out.append(_dump({"fingerprint": digest, "normalized": norm}))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

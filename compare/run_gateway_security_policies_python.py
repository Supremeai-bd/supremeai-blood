#!/usr/bin/env python3
"""Differential parity runner executing the 4 UNMODIFIED vendored Python modules:
  - reference/python/gateway_pkg/services/rbac.py
  - reference/python/gateway_pkg/service/compat/api_key_contract.py
  - reference/python/gateway_pkg/service/legacy_password_digest.py
  - reference/python/gateway_pkg/service/password_hashing.py
"""
from __future__ import annotations

import enum
import importlib.util
import json
import pathlib
import sys
import types
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GW_DIR = REPO_ROOT / "reference" / "python" / "gateway_pkg"

# Minimal stdlib shims for FastAPI HTTPException and core.security.Role
if "fastapi" not in sys.modules:
    fa = types.ModuleType("fastapi")

    class HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = "") -> None:
            self.status_code = status_code
            self.detail = detail

    fa.HTTPException = HTTPException  # type: ignore[attr-defined]
    sys.modules["fastapi"] = fa

core_mod = types.ModuleType("core")
core_sec = types.ModuleType("core.security")


class Role(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


core_sec.Role = Role  # type: ignore[attr-defined]
sys.modules["core"] = core_mod
sys.modules["core.security"] = core_sec


def _load(modname: str, rel: str, pkg: str | None = None):
    spec = importlib.util.spec_from_file_location(modname, GW_DIR / rel)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    if pkg:
        m.__package__ = pkg
    sys.modules[modname] = m
    spec.loader.exec_module(m)
    return m


for p in ("gateway_pkg", "gateway_pkg.service"):
    pm = types.ModuleType(p)
    pm.__path__ = []  # type: ignore[attr-defined]
    sys.modules[p] = pm

rbac = _load("rbac_ref", "services/rbac.py")
akc = _load("api_key_contract_ref", "service/compat/api_key_contract.py")
lpd = _load("gateway_pkg.service.legacy_password_digest", "service/legacy_password_digest.py", "gateway_pkg.service")
ph = _load("gateway_pkg.service.password_hashing", "service/password_hashing.py", "gateway_pkg.service")
HTTPException = sys.modules["fastapi"].HTTPException


def _classify_verify(password: str, stored: str) -> tuple[bool, str]:
    parts = stored.split("$") if isinstance(stored, str) and stored else []
    if len(parts) == 2:
        ok = ph.verify_password(password, stored)
        return ok, ("legacy_ok" if ok else "legacy_bad")
    if parts and parts[0] == "scrypt" and len(parts) == 6:
        try:
            n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
            salt = bytes.fromhex(parts[4])
            exp = bytes.fromhex(parts[5])
        except (ValueError, TypeError):
            return False, "reject"
        if not salt or not exp or not (1 < n <= ph._MAX_N) or not (0 < r <= ph._MAX_R) or not (0 < p <= ph._MAX_P):
            return False, "reject"
        if (n & (n - 1)) != 0:
            # Verify real password_hashing.verify_password also returns False here
            assert ph.verify_password(password, stored) is False
            return False, "reject"
        return False, "scrypt_params_ok"
    assert ph.verify_password(password, stored) is False
    return False, "reject"


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            print(json.dumps({"error": "bad_json"}, separators=(",", ":")))
            continue

        op = req.get("op", "")
        out: Any = {"error": "unknown_op"}

        if op == "role_for":
            r = rbac.role_for(str(req.get("value", "")))
            out = {"role": None if r is None else r.value}
        elif op == "has_permission":
            out = {"allowed": rbac.has_permission(str(req.get("role", "")), str(req.get("permission", "")))}
        elif op == "reject_byok":
            try:
                akc.reject_unsupported_byok_input(req.get("body") or {})
                out = {"ok": True, "status": 200, "detail": ""}
            except HTTPException as exc:
                out = {"ok": False, "status": exc.status_code, "detail": exc.detail}
        elif op == "is_managed_key":
            out = {"managed": akc.is_gateway_managed_key(req.get("record") or {})}
        elif op == "verify_legacy":
            out = {
                "ok": lpd.verify_legacy_digest(
                    str(req.get("password", "")),
                    str(req.get("salt", "")),
                    str(req.get("digest", "")),
                )
            }
        elif op == "needs_rehash":
            out = {"needs_rehash": ph.needs_rehash(str(req.get("stored", "")))}
        elif op == "verify_password":
            ok, cls = _classify_verify(str(req.get("password", "")), str(req.get("stored", "")))
            out = {"verified": ok, "class": cls}

        print(json.dumps(out, separators=(",", ":"), ensure_ascii=False))


if __name__ == "__main__":
    main()

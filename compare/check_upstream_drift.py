#!/usr/bin/env python3
"""Automated upstream drift checker against Supremeai-bd/supremeai.

Compares every vendored file under `reference/python/` against the Git tree of
`Supremeai-bd/supremeai` at a target ref (default: `main`) using exact Git blob
SHA-1 hashes via a single `gh api` recursive tree call.

Usage:
    python3 compare/check_upstream_drift.py                    # check against main
    python3 compare/check_upstream_drift.py --ref 52f465297    # verify pinned baseline
    python3 compare/check_upstream_drift.py --json             # machine-readable JSON
    python3 compare/check_upstream_drift.py --fail-on-drift    # exit 1 on drift
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF_DIR = ROOT / "reference" / "python"
UPSTREAM_REPO = "Supremeai-bd/supremeai"
PINNED_SHA = "52f465297"

# Explicit mapping for non-obvious vendored paths -> upstream paths in Supremeai-bd/supremeai
EXACT_MAP: dict[str, str] = {
    "circuit_breaker.py": "apps/gateway/circuit_breaker.py",
    "sanitization.py": "apps/gateway/sanitization.py",
    "audit_pkg/mcp_audit.py": "apps/core/mcp_runtime/mcp_audit.py",
    "mcp_pkg/mcp_client.py": "apps/core/mcp_runtime/mcp_client.py",
    "tower_pkg/tower_authz.py": "apps/core/mcp_runtime/tower_authz.py",
    "gateway_retired/dynamic_llm_router.py": "apps/gateway/dynamic_llm_router.py",
    "rl_pkg/rate_limit.py": "apps/gateway/rate_limit.py",
    "rl_pkg/config.py": "apps/gateway/config.py",
    "gateway_pkg/response_guard.py": "apps/gateway/service/response_guard.py",
    "gateway_pkg/trivial_input.py": "apps/gateway/service/trivial_input.py",
    "gateway_pkg/config/api_key_types.json": "apps/gateway/config/api_key_types.json",
    "gateway_pkg/config/network-policy.json": "apps/core/security/contract_data/network-policy.json",
    "gateway_pkg/services/rbac.py": "apps/gateway/services/rbac.py",
}

# Prefix mapping rules (checked after EXACT_MAP)
PREFIX_MAP: list[tuple[str, str]] = [
    ("adaptive_engine/", "apps/core/adaptive_engine/"),
    ("adaptive_pkg/", "apps/core/adaptive_engine/"),
    ("core/mcp_runtime/", "apps/core/mcp_runtime/"),
    ("core_contracts/", "apps/core/contracts/"),
    ("core_utils/", "apps/core/utils/"),
    ("utils/", "apps/core/utils/"),
    ("core_pkg/", "apps/core/"),
    ("gateway_pkg/", "apps/gateway/"),
]

# Tracked upstream directories scanned for newly added .py files not yet vendored
TRACKED_UPSTREAM_DIRS: tuple[str, ...] = (
    "apps/gateway/",
    "apps/core/policy/",
    "apps/core/governance/",
    "apps/core/limits/",
    "apps/core/finops/",
    "apps/core/services/brain/",
    "apps/core/security/",
    "apps/core/routing/",
)


def git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def map_vendored_to_upstream(rel: str) -> str | None:
    if rel in EXACT_MAP:
        return EXACT_MAP[rel]
    for pfx, up_pfx in PREFIX_MAP:
        if rel.startswith(pfx):
            return up_pfx + rel[len(pfx):]
    return None


def fetch_upstream_tree(repo: str, ref: str) -> tuple[str, dict[str, str]]:
    commit_out = subprocess.check_output(
        ["gh", "api", f"/repos/{repo}/commits/{ref}", "--jq", ".sha"],
        text=True,
    ).strip()
    tree_out = subprocess.check_output(
        ["gh", "api", f"/repos/{repo}/git/trees/{commit_out}?recursive=1"],
        text=True,
    )
    tree_json = json.loads(tree_out)
    blobs: dict[str, str] = {}
    for entry in tree_json.get("tree", []):
        if entry.get("type") == "blob":
            blobs[entry["path"]] = entry["sha"]
    return commit_out, blobs


def is_empty_shim_init(path: Path) -> bool:
    return path.name == "__init__.py" and path.stat().st_size == 0


def collect_vendored_files() -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    for p in sorted(REF_DIR.rglob("*")):
        if not p.is_file():
            continue
        if "__pycache__" in p.parts or p.suffix == ".pyc":
            continue
        if is_empty_shim_init(p):
            continue
        rel = p.relative_to(REF_DIR).as_posix()
        out.append((rel, p))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Check vendored Python references against upstream Supremeai-bd/supremeai.")
    ap.add_argument("--repo", default=UPSTREAM_REPO, help="Upstream GitHub repo (owner/name)")
    ap.add_argument("--ref", default="main", help="Upstream branch, tag, or commit SHA (default: main)")
    ap.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON report")
    ap.add_argument("--fail-on-drift", action="store_true", help="Exit 1 if any vendored file drifted or went missing")
    args = ap.parse_args()

    resolved_sha, upstream_blobs = fetch_upstream_tree(args.repo, args.ref)
    vendored = collect_vendored_files()

    in_sync: list[dict] = []
    drifted: list[dict] = []
    missing_upstream: list[dict] = []
    unmapped_local: list[str] = []
    mapped_upstream_paths: set[str] = set()

    for rel, path in vendored:
        up = map_vendored_to_upstream(rel)
        if up is None:
            unmapped_local.append(rel)
            continue
        mapped_upstream_paths.add(up)
        local_sha = git_blob_sha1(path.read_bytes())
        up_sha = upstream_blobs.get(up)
        if up_sha is None:
            # Some vendored __init__.py files are local package shims not present upstream
            if path.name == "__init__.py":
                continue
            missing_upstream.append({"local": rel, "upstream": up, "local_sha": local_sha[:12]})
        elif up_sha == local_sha:
            in_sync.append({"local": rel, "upstream": up, "sha": local_sha[:12]})
        else:
            drifted.append({
                "local": rel,
                "upstream": up,
                "local_sha": local_sha[:12],
                "upstream_sha": up_sha[:12],
            })

    untracked_upstream: list[str] = []
    for up_path in sorted(upstream_blobs.keys()):
        if not up_path.endswith(".py") or up_path.endswith("/__init__.py"):
            continue
        if "/tests/" in up_path:
            continue
        if any(up_path.startswith(d) for d in TRACKED_UPSTREAM_DIRS):
            if up_path not in mapped_upstream_paths:
                untracked_upstream.append(up_path)

    report = {
        "upstream_repo": args.repo,
        "requested_ref": args.ref,
        "resolved_sha": resolved_sha,
        "pinned_baseline_sha": PINNED_SHA,
        "counts": {
            "in_sync": len(in_sync),
            "drifted": len(drifted),
            "missing_upstream": len(missing_upstream),
            "unmapped_local": len(unmapped_local),
            "untracked_upstream": len(untracked_upstream),
        },
        "drifted": drifted,
        "missing_upstream": missing_upstream,
        "unmapped_local": unmapped_local,
        "untracked_upstream": untracked_upstream,
    }

    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Upstream: {args.repo} @ {args.ref} (resolved {resolved_sha[:12]}, pinned {PINNED_SHA})")
        print(
            f"Summary : in_sync={len(in_sync)} drifted={len(drifted)} "
            f"missing_upstream={len(missing_upstream)} unmapped_local={len(unmapped_local)} "
            f"untracked_upstream={len(untracked_upstream)}"
        )
        if drifted:
            print("\nDrifted files:")
            for item in drifted:
                print(f"  DRIFT   {item['upstream']} (local={item['local_sha']} upstream={item['upstream_sha']}) <- {item['local']}")
        if missing_upstream:
            print("\nMissing upstream (moved/deleted):")
            for item in missing_upstream:
                print(f"  MISSING {item['upstream']} <- {item['local']}")
        if unmapped_local:
            print("\nUnmapped local files:")
            for rel in unmapped_local:
                print(f"  UNMAP   {rel}")
        if untracked_upstream:
            print(f"\nNew/untracked upstream .py files in tracked dirs ({len(untracked_upstream)}):")
            for up_path in untracked_upstream:
                print(f"  NEW     {up_path}")

    if args.fail_on_drift and (drifted or missing_upstream or unmapped_local):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

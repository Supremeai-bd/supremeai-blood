#!/usr/bin/env python3
"""Reference Python runner for supabase_vector_backend parity suite."""
from __future__ import annotations

import importlib.util
import json
import logging
import sys
import types
from pathlib import Path

logging.disable(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "reference" / "python" / "adaptive_engine" / "supabase_vector_backend.py"


class _DummyLogger:
    def debug(self, *a, **k):
        pass

    def warning(self, *a, **k):
        pass

    def info(self, *a, **k):
        pass


class _FakeTableOp:
    def __init__(self, state, table_name, payload):
        self._state = state
        self._table_name = table_name
        self._payload = payload

    def execute(self):
        if self._state["client_raises"]:
            raise RuntimeError("upsert boom")
        self._state["last_table"] = self._table_name
        self._state["last_upsert"] = self._payload
        return types.SimpleNamespace(data=[self._payload])


class _FakeTable:
    def __init__(self, state, table_name):
        self._state = state
        self._table_name = table_name

    def upsert(self, payload):
        return _FakeTableOp(self._state, self._table_name, payload)


class _FakeRpcOp:
    def __init__(self, state, rpc_name, params):
        self._state = state
        self._rpc_name = rpc_name
        self._params = params

    def execute(self):
        self._state["called_rpc"] = True
        self._state["last_rpc"] = (self._rpc_name, self._params)
        if self._state["rpc_raises"]:
            raise RuntimeError("rpc boom")
        return types.SimpleNamespace(data=self._state["response_data"])


class _FakeClient:
    def __init__(self, state):
        self._state = state

    def table(self, name):
        return _FakeTable(self._state, name)

    def rpc(self, name, params):
        return _FakeRpcOp(self._state, name, params)


class _FakeSupabaseDB:
    def __init__(self, state):
        self._state = state

    @property
    def client(self):
        if self._state["attr_raises"]:
            raise RuntimeError("attr boom")
        return _FakeClient(self._state) if self._state["client_present"] else None


def _round_milli(f: float) -> int:
    return int(f * 1000.0 + 0.5) if f >= 0.0 else int(f * 1000.0 - 0.5)


def _load_backend(state):
    for pkg in ("core", "core.monitoring", "core.monitoring.logging_config", "core.database", "core.database.supabase_client"):
        m = types.ModuleType(pkg)
        sys.modules[pkg] = m
    sys.modules["core.monitoring.logging_config"].logger = _DummyLogger()
    sys.modules["core.database.supabase_client"].db = _FakeSupabaseDB(state)

    spec = importlib.util.spec_from_file_location("adaptive_engine.supabase_vector_backend", str(SRC))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["adaptive_engine.supabase_vector_backend"] = mod
    spec.loader.exec_module(mod)
    return mod.SupabaseVectorBackend


def main() -> int:
    state = {
        "client_present": False,
        "attr_raises": False,
        "client_raises": False,
        "rpc_raises": False,
        "response_data": None,
        "last_table": None,
        "last_upsert": None,
        "called_rpc": False,
        "last_rpc": None,
    }
    BackendCls = _load_backend(state)
    b = BackendCls()

    out = []
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        op = req["op"]
        if op == "new":
            b = BackendCls()
            out.append(json.dumps({"ok": True}, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        elif op == "is_available":
            state["client_present"] = bool(req.get("client_present", False))
            state["attr_raises"] = bool(req.get("attr_raises", False))
            out.append(json.dumps({"available": b.is_available}, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        elif op == "upsert":
            state["client_present"] = bool(req.get("client_present", True))
            state["attr_raises"] = bool(req.get("attr_raises", False))
            state["client_raises"] = bool(req.get("client_raises", False))
            state["last_upsert"] = None
            ok = b.upsert(
                exp_id=req["exp_id"],
                text=req.get("text", ""),
                embedding=req.get("embedding", []),
                result=req.get("result", ""),
                response_text=req.get("response_text", ""),
                user_id=req.get("user_id", ""),
            )
            payload = None
            if ok and state["last_upsert"] is not None:
                p = state["last_upsert"]
                payload = {
                    "agent_id": p["agent_id"],
                    "content": p["content"],
                    "embedding_len": len(p["embedding"]),
                    "id": p["id"],
                    "importance_milli": _round_milli(p["importance_score"]),
                    "memory_type": p["memory_type"],
                    "metadata": p["metadata"],
                }
            out.append(json.dumps({"ok": bool(ok), "payload": payload}, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
        elif op == "query":
            state["client_present"] = bool(req.get("client_present", True))
            state["attr_raises"] = bool(req.get("attr_raises", False))
            state["rpc_raises"] = bool(req.get("rpc_raises", False))
            state["response_data"] = req.get("response_data", None)
            state["called_rpc"] = False
            state["last_rpc"] = None
            rows = b.query(
                query_embedding=req.get("query_embedding", []),
                limit=req.get("limit", 5),
                threshold=req.get("threshold", 0.3),
            )
            norm_rows = [
                {
                    "content": r["content"],
                    "id": r["id"],
                    "metadata": r["metadata"],
                    "similarity_milli": _round_milli(r["similarity"]),
                    "source": r["source"],
                }
                for r in rows
            ]
            rpc_params = None
            if state["called_rpc"] and state["last_rpc"] is not None:
                rpc_name, params = state["last_rpc"]
                rpc_params = {
                    "embedding_len": len(params["query_embedding"]),
                    "filter_collection": params["filter_collection"],
                    "match_count": params["match_count"],
                    "match_threshold_milli": _round_milli(params["match_threshold"]),
                    "rpc_name": rpc_name,
                }
            out.append(json.dumps(
                {"called_rpc": state["called_rpc"], "results": norm_rows, "rpc_params": rpc_params},
                separators=(",", ":"),
                sort_keys=True,
                ensure_ascii=False,
            ))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

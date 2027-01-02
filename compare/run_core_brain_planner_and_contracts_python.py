#!/usr/bin/env python3
"""Reference Python runner for Phase 3.1b `core_brain_planner_and_contracts` parity suite."""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAIN = ROOT / "reference" / "python" / "core_pkg" / "services" / "brain"


def _install_pydantic_shim():
    if "pydantic" in sys.modules:
        return
    pyd = types.ModuleType("pydantic")

    class ValidationError(ValueError):
        pass

    class _FieldInfo:
        def __init__(self, default=..., default_factory=None):
            self.default = default
            self.default_factory = default_factory

    def Field(default=..., *, default_factory=None, **kw):
        return _FieldInfo(default=default, default_factory=default_factory)

    def ConfigDict(**kw):
        return kw

    def field_validator(*_a, **_kw):
        return lambda fn: fn

    def model_validator(*_a, **_kw):
        return lambda fn: fn

    class BaseModel:
        def __init__(self, **kwargs):
            for cls in reversed(type(self).__mro__):
                for name, val in vars(cls).items():
                    if name.startswith("_") or callable(val) or name == "model_config":
                        continue
                    if isinstance(val, _FieldInfo):
                        if name in kwargs:
                            setattr(self, name, kwargs[name])
                        elif val.default_factory is not None:
                            setattr(self, name, val.default_factory())
                        elif val.default is not ...:
                            setattr(self, name, val.default)
                    else:
                        if name not in kwargs and not hasattr(self, name):
                            setattr(self, name, val)
            for k, v in kwargs.items():
                setattr(self, k, v)

    pyd.BaseModel = BaseModel
    pyd.ConfigDict = ConfigDict
    pyd.Field = Field
    pyd.ValidationError = ValidationError
    pyd.field_validator = field_validator
    pyd.model_validator = model_validator
    sys.modules["pydantic"] = pyd


def _load():
    _install_pydantic_shim()
    for pkg in ("core", "core.services", "core.services.brain"):
        m = types.ModuleType(pkg)
        m.__path__ = [str(BRAIN)] if pkg == "core.services.brain" else []
        sys.modules[pkg] = m

    def _imp(name: str, filename: str):
        spec = importlib.util.spec_from_file_location(name, str(BRAIN / filename))
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = "core.services.brain"
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    rtr = _imp("core.services.brain.router", "router.py")
    bcc = _imp("core.services.brain.brain_capability_contract", "brain_capability_contract.py")
    bdp = _imp("core.services.brain.brain_dynamic_planner", "brain_dynamic_planner.py")

    # Minimal main stub providing GoalContract, RouteRequest, assess_uncertainty_status (verbatim from brain/main.py)
    main_mod = types.ModuleType("core.services.brain.main")

    class _AttemptObj:
        def __init__(self, outcome: str):
            self.outcome = outcome

    class RouteRequest:
        def __init__(self, task, clarification=None, previous_attempts=None, acceptance_criteria=None, goal_context=None):
            self.task = task
            self.clarification = clarification
            self.previous_attempts = [
                _AttemptObj(a["outcome"]) if isinstance(a, dict) else a
                for a in (previous_attempts or [])
            ]
            self.acceptance_criteria = list(acceptance_criteria or [])
            self.goal_context = list(goal_context or [])

    class GoalContract:
        def __init__(self, **kw):
            self.schema_version = 1
            self.context_trust = "untrusted_caller_input"
            for k, v in kw.items():
                setattr(self, k, v)

    def assess_uncertainty_status(req):
        if req.clarification and req.clarification.strip():
            return "clarified"
        if any(attempt.outcome == "partial" for attempt in req.previous_attempts):
            return "needs_clarification"
        return "not_assessed"

    main_mod.RouteRequest = RouteRequest
    main_mod.GoalContract = GoalContract
    main_mod.assess_uncertainty_status = assess_uncertainty_status
    sys.modules["core.services.brain.main"] = main_mod

    ggc = _imp("core.services.brain.golden_goal_contract", "golden_goal_contract.py")
    return rtr, bcc, bdp, ggc, assess_uncertainty_status


def _dump(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def main() -> int:
    _rtr, bcc, bdp, ggc, _assess = _load()
    out = []
    for raw in sys.stdin.read().splitlines():
        if not raw.strip():
            continue
        req = json.loads(raw)
        op = req["op"]

        if op == "catalog_binding":
            caps = [
                bcc.DiscoveredCapability(
                    name=n, domain="d", risk="read", summary="s", description="d", parameters={}, outputs={}
                )
                for n in (req.get("capabilities") or [])
            ]
            try:
                bcc.validate_catalog_binding(
                    tenant_id=req.get("tenant_id"),
                    catalog_revision=req.get("catalog_revision"),
                    snapshot_id=req.get("snapshot_id"),
                    capabilities=caps,
                )
                bind_ok, bind_err = True, ""
            except ValueError as exc:
                bind_ok, bind_err = False, str(exc)
            disc = bcc.build_capability_discovery(
                tenant_id=req.get("tenant_id"),
                catalog_revision=req.get("catalog_revision"),
                snapshot_id=req.get("snapshot_id"),
                capabilities=caps,
            )
            out.append(_dump({
                "bind_error": bind_err,
                "bind_ok": bind_ok,
                "catalog_revision": disc.catalog_revision,
                "snapshot_id": disc.snapshot_id,
                "status": disc.status,
            }))

        elif op == "build_dynamic_plan":
            caps = []
            for c in (req.get("capabilities") or []):
                params = {
                    k: bcc.CapabilityParameter(
                        type=v.get("type", "string"),
                        required=bool(v.get("required", False)),
                        description=v.get("description") or None,
                    )
                    for k, v in (c.get("parameters") or {}).items()
                }
                outs = {
                    k: bcc.CapabilityParameter(
                        type=v.get("type", "string"),
                        required=bool(v.get("required", False)),
                        description=v.get("description") or None,
                    )
                    for k, v in (c.get("outputs") or {}).items()
                }
                caps.append(bcc.DiscoveredCapability(
                    name=c["name"], domain=c.get("domain", ""), risk=c.get("risk", "read"),
                    summary=c.get("summary", ""), description=c.get("description", ""),
                    parameters=params, outputs=outs,
                ))
            attempts = [
                bdp.PreviousCapabilityAttempt(capability_name=a["capability_name"], outcome=a["outcome"])
                for a in (req.get("previous_attempts") or [])
            ]
            plan = bdp.build_dynamic_plan(
                goal=req.get("goal", ""),
                capabilities=caps,
                budget=req.get("budget") or {"max_steps": 0, "max_tool_calls": 0, "deadline_ms": 30000},
                requires_confirmation=bool(req.get("requires_confirmation", False)),
                security_boundary=req.get("security_boundary", "none"),
                previous_attempts=attempts,
                prior_adaptation_count=int(req.get("prior_adaptation_count", 0)),
                remaining_budget=req.get("remaining_budget"),
                clarification_provided=bool(req.get("clarification_provided", False)),
            )
            out.append(_dump({
                "adaptation_count": plan.adaptation_count,
                "alternatives": list(plan.alternatives),
                "budget": {
                    "deadline_ms": plan.budget["deadline_ms"],
                    "max_steps": plan.budget["max_steps"],
                    "max_tool_calls": plan.budget["max_tool_calls"],
                },
                "status": plan.status,
                "steps": [
                    {
                        "approval_required": s.approval_required,
                        "capability_name": s.capability_name,
                        "depends_on": list(s.depends_on),
                        "expected_outputs": list(s.expected_outputs),
                        "input_bindings": [
                            {"from_step": b.from_step, "input_name": b.input_name, "output_name": b.output_name}
                            for b in s.input_bindings
                        ],
                        "required_inputs": list(s.required_inputs),
                        "risk": s.risk,
                        "step_id": s.step_id,
                    }
                    for s in plan.steps
                ],
            }))

        elif op == "goal_contract_case":
            case = req["case"]
            try:
                ggc.validate_goal_contract_case(case)
                val_ok, val_err = True, ""
            except ValueError as exc:
                val_ok, val_err = False, str(exc)
            if val_ok:
                failures = ggc.evaluate_goal_contract_case(case)
                r = ggc._build_request(case)
                st = _assess(r)
                cs = "caller_supplied" if r.acceptance_criteria else "not_supplied"
                out.append(_dump({
                    "criteria_source": cs,
                    "failures": failures,
                    "uncertainty_status": st,
                    "validate_error": "",
                    "validate_ok": True,
                }))
            else:
                out.append(_dump({
                    "criteria_source": "",
                    "failures": [],
                    "uncertainty_status": "",
                    "validate_error": val_err,
                    "validate_ok": False,
                }))
        else:
            raise ValueError(f"unknown op: {op}")

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

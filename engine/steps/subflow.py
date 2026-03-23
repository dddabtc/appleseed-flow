"""Step type: subflow — load and run another flow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engine.errors import ErrorType, FlowError


def execute_subflow(step: dict[str, Any], runner: Any, state_data: dict[str, Any], base_dir: str | None = None) -> dict[str, Any]:
    flow_path = step.get("flow_path") or step.get("flow_id")
    if not flow_path:
        raise FlowError(ErrorType.FATAL, "Subflow step requires flow_path or flow_id", step.get("id"))

    path = Path(base_dir or ".") / flow_path
    mode = step.get("error_propagation", "summary")
    mapped_inputs = dict(state_data)
    for key, value in step.get("input_mapping", {}).items():
        if isinstance(value, str) and value in state_data:
            mapped_inputs[key] = state_data[value]
        else:
            mapped_inputs[key] = value
    try:
        sub_state = runner.run(flow_path=str(path), inputs=mapped_inputs)
    except Exception as exc:
        raise _propagate(step, mode, exc)

    if sub_state.status != "completed":
        raise _propagate(step, mode, sub_state)

    return {step.get("output_key", "subflow_result"): sub_state.data}


def _propagate(step: dict[str, Any], mode: str, source: Any) -> FlowError:
    if isinstance(source, FlowError):
        error_type = source.error_type
        message = source.message
        detail = source.detail
    else:
        error_type = ErrorType.FATAL
        message = getattr(source, "error", "subflow failed") or "subflow failed"
        detail = {
            "status": getattr(source, "status", None),
            "error_type": getattr(source, "error_type", None),
            "step_id": getattr(source, "current_step_id", None),
        }

    if mode == "opaque":
        return FlowError(ErrorType.FATAL, "subflow failed", step.get("id"))
    if mode == "summary":
        return FlowError(error_type, message, step.get("id"))
    return FlowError(error_type, message, step.get("id"), detail=detail)

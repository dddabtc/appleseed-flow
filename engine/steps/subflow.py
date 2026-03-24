"""Step type: subflow — load and run another flow with configurable propagation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from engine.errors import ErrorType, FlowError


SubflowLoader = Callable[[str], dict[str, Any]]


def execute_subflow(
    step: dict[str, Any],
    state_or_runner: Any,
    state_data_or_run_subflow: Any,
    run_subflow: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
    loader: SubflowLoader | None = None,
    base_dir: str | None = None,
) -> dict[str, Any]:
    """Support both direct runner execution and injected subflow execution."""

    if run_subflow is None and hasattr(state_or_runner, "run"):
        runner = state_or_runner
        state_data = state_data_or_run_subflow
        run_subflow = lambda flow_ref, inputs: _run_with_runner(runner, flow_ref, inputs)
    else:
        state_data = state_or_runner
        run_subflow = state_data_or_run_subflow

    if "flow" in step:
        flow_ref = {"flow": step["flow"]}
    elif "flow_path" in step:
        path = Path(base_dir or ".") / step["flow_path"]
        flow_ref = {"flow_path": str(path)}
    elif "flow_id" in step:
        if loader is not None:
            flow_ref = loader(step["flow_id"])
        else:
            # Default: resolve flow_id as a relative path (common convention)
            path = Path(base_dir or ".") / step["flow_id"]
            if path.exists():
                flow_ref = {"flow_path": str(path)}
            else:
                raise FlowError(
                    error_type=ErrorType.FATAL,
                    message=f"Subflow step '{step.get('id')}' could not resolve flow_id '{step['flow_id']}' — file not found: {path}",
                    step_id=step.get("id"),
                )
    else:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"Subflow step '{step.get('id')}' could not resolve a flow",
            step_id=step.get("id"),
        )

    mode = step.get("error_propagation", "summary")
    mapped_inputs = dict(state_data)
    for key, value in step.get("input_mapping", {}).items():
        mapped_inputs[key] = state_data.get(value, value) if isinstance(value, str) else value

    try:
        result = run_subflow(flow_ref, mapped_inputs)
    except FlowError as exc:
        raise _propagate(step, mode, exc) from exc
    except Exception as exc:
        raise _propagate(step, mode, exc) from exc

    return {step.get("output_key", "subflow_result"): result}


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


def _run_with_runner(runner: Any, flow_ref: dict[str, Any], state_data: dict[str, Any]) -> dict[str, Any]:
    if "flow_path" in flow_ref:
        state = runner.run(flow_path=flow_ref["flow_path"], inputs=dict(state_data))
    else:
        flow_data = flow_ref.get("flow", flow_ref)
        if "flow" not in flow_data:
            flow_data = {"flow": flow_data}
        state = runner.run(flow_data=flow_data, inputs=dict(state_data))

    if state.status != "completed":
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=state.error or "subflow failed",
            step_id=state.current_step_id,
            detail={"execution_id": state.execution_id, "error_type": state.error_type},
        )

    return state.data

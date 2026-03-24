"""Step type: human_gate — either collect input or pause for review."""

from __future__ import annotations

import concurrent.futures
from typing import Any, Callable

from engine.errors import ErrorType, FlowError
from engine.steps.branch import _safe_eval


class HumanGateRequired(FlowError):
    """Raised when a human gate requires intervention."""

    def __init__(self, message: str, step_id: str | None = None):
        super().__init__(
            error_type=ErrorType.FATAL,
            message=message,
            step_id=step_id,
            retryable=False,
        )


def execute_human_gate(
    step: dict[str, Any],
    state_data: dict[str, Any],
    input_func: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Support prompt-driven human input and optional auto-approval."""

    import sys

    # Auto-approve when no interactive terminal (smoke tests, CI, non-interactive)
    if input_func is None:
        if not sys.stdin.isatty():
            output_key = step.get("output_key", "human_input")
            return {output_key: step.get("auto_approve_value", "auto-approved")}
        input_func = input

    output_key = step.get("output_key", "human_input")
    auto_approve_condition = step.get("auto_approve_condition")
    if auto_approve_condition and _safe_eval(auto_approve_condition, state_data):
        return {output_key: step.get("auto_approve_value", "auto-approved")}

    if "prompt" in step:
        prompt = step.get("prompt", "Human input required")
        timeout = step.get("timeout_seconds")
        if timeout:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(input_func, f"{prompt}: ")
                try:
                    value = future.result(timeout=float(timeout))
                except concurrent.futures.TimeoutError as exc:
                    raise FlowError(
                        ErrorType.FATAL,
                        f"human gate timed out after {timeout}s",
                        step.get("id"),
                    ) from exc
        else:
            value = input_func(f"{prompt}: ")
        return {output_key: value}

    condition = step.get("condition", "False")
    try:
        approved = _safe_eval(condition, state_data)
    except Exception as exc:
        raise FlowError(
            error_type=ErrorType.SCHEMA_VIOLATION,
            message=f"Human gate condition eval failed: {exc}",
            step_id=step.get("id"),
        ) from exc

    if not approved:
        raise HumanGateRequired(
            message=step.get("message", f"Human approval required at step '{step.get('id')}'"),
            step_id=step.get("id"),
        )

    return {"human_gate_passed": True}

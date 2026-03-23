"""Step type: human_gate — prompt stdin, optional timeout."""

from __future__ import annotations

import concurrent.futures
from typing import Any, Callable

from engine.errors import ErrorType, FlowError
from engine.steps.branch import _safe_eval


def execute_human_gate(step: dict[str, Any], state_data: dict[str, Any], input_func: Callable[[str], str] = input) -> dict[str, Any]:
    prompt = step.get("prompt", "Human input required")
    timeout = step.get("timeout_seconds")
    output_key = step.get("output_key", "human_input")
    auto_approve_condition = step.get("auto_approve_condition")

    if auto_approve_condition and _safe_eval(auto_approve_condition, state_data):
        return {output_key: step.get("auto_approve_value", "auto-approved")}

    if timeout:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(input_func, f"{prompt}: ")
            try:
                value = future.result(timeout=float(timeout))
            except concurrent.futures.TimeoutError as exc:
                raise FlowError(ErrorType.FATAL, f"human gate timed out after {timeout}s", step.get("id")) from exc
    else:
        value = input_func(f"{prompt}: ")

    return {output_key: value}

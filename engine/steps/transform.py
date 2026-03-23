"""Step type: transform — render or derive deterministic values into state."""

from __future__ import annotations

from typing import Any

from engine.errors import ErrorType, FlowError
from engine.steps.branch import _safe_eval
from engine.templates.renderer import render_step_input, render_template


def execute_transform(step: dict[str, Any], state_data: dict[str, Any]) -> dict[str, Any]:
    """Support the simple input-rendering path plus a few explicit transform modes."""

    if "input" in step:
        return render_step_input(step["input"], state_data)

    mode = step.get("mode", "jinja2")
    output_key = step.get("output_key", "transformed")

    if mode == "jinja2":
        template = step.get("template", "")
        return {output_key: render_template(template, state_data)}

    if mode == "jsonpath":
        expr = step.get("expression", "$")
        return {output_key: _simple_jsonpath(state_data, expr)}

    if mode in ("python_eval", "python_expr"):
        expr = step.get("expression", "None")
        return {output_key: _safe_eval_value(expr, state_data)}

    raise FlowError(ErrorType.FATAL, f"Unknown transform mode: {mode}", step.get("id"))


def _simple_jsonpath(data: Any, expr: str) -> Any:
    if expr == "$":
        return data
    if not expr.startswith("$."):
        raise ValueError("Only simple $.a.b paths are supported")
    current = data
    for part in expr[2:].split("."):
        if isinstance(current, dict):
            current = current[part]
        else:
            raise KeyError(part)
    return current


def _safe_eval_value(expr: str, variables: dict[str, Any]) -> Any:
    if any(token in expr for token in ("import", "__", "exec", "eval", "open", "getattr")):
        raise FlowError(ErrorType.FATAL, "Forbidden token in transform expression")
    safe_builtins = {
        "len": len,
        "str": str,
        "int": int,
        "float": float,
        "bool": bool,
        "min": min,
        "max": max,
        "sum": sum,
    }
    return eval(expr, {"__builtins__": {}}, {**variables, **safe_builtins})  # noqa: S307

"""Step type: loop — iterate over values or execute a nested body per item."""

from __future__ import annotations

from typing import Any, Callable

from engine.errors import ErrorType, FlowError
from engine.steps.branch import _safe_eval
from engine.templates.renderer import render_step_input, render_template


def execute_loop(
    step: dict[str, Any],
    state_data: dict[str, Any],
    execute_body: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Support simple template loops and nested-body loops."""

    if step.get("body") and execute_body is not None:
        return _execute_body_loop(step, state_data, execute_body)
    return _execute_template_loop(step, state_data)


def _execute_body_loop(
    step: dict[str, Any],
    state_data: dict[str, Any],
    execute_body: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
) -> dict[str, Any]:
    items = _resolve_items(step.get("items"), state_data, step.get("items_var"))
    iterator = step.get("iterator", step.get("item_name", "item"))
    result_key = step.get("result_key", step.get("collect_as", f"{step.get('id')}_results"))
    body = step.get("body")
    if not isinstance(body, dict):
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"Loop step '{step.get('id')}' requires a body step",
            step_id=step.get("id"),
        )

    results: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        local_state = dict(state_data)
        local_state[iterator] = item
        local_state["loop_index"] = index
        local_state[f"{iterator}_index"] = index
        body_step = {
            "id": f"{step.get('id')}_{index}_{body.get('id', 'body')}",
            **body,
            "input": render_step_input(body.get("input", {}), local_state),
        }
        results.append(execute_body(body_step, local_state))
    return {result_key: results, "iterations": len(results)}


def _execute_template_loop(step: dict[str, Any], state_data: dict[str, Any]) -> dict[str, Any]:
    items = _resolve_items(step.get("items"), state_data, step.get("items_var"))
    max_iterations = int(step.get("max_iterations", max(len(items), 1)))
    exit_condition = step.get("exit_condition")
    collect_as = step.get("collect_as", step.get("result_key", "loop_results"))
    item_name = step.get("item_name", step.get("iterator", "item"))
    template = step.get("template")

    results: list[Any] = []
    iterations = 0

    while iterations < max_iterations:
        if items and iterations >= len(items):
            break

        local = dict(state_data)
        current = items[iterations] if items else iterations
        local[item_name] = current
        local["loop_index"] = iterations

        if exit_condition and _safe_eval(exit_condition, local):
            break

        if template is not None:
            results.append(render_template(str(template), local))
        else:
            results.append(current)
        iterations += 1

    return {collect_as: results, "iterations": iterations}


def _resolve_items(raw_items: Any, state_data: dict[str, Any], items_var: str | None = None) -> list[Any]:
    if isinstance(raw_items, list):
        return raw_items
    if isinstance(raw_items, str):
        if raw_items in state_data and isinstance(state_data[raw_items], list):
            return state_data[raw_items]
        rendered = render_step_input({"items": raw_items}, state_data)["items"]
        if isinstance(rendered, list):
            return rendered
    if items_var:
        value = state_data.get(items_var, [])
        if not isinstance(value, list):
            raise FlowError(
                ErrorType.SCHEMA_VIOLATION,
                f"Loop items_var '{items_var}' must resolve to list",
            )
        return value
    return []

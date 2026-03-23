"""Step type: loop — iterate over items or until exit condition."""

from __future__ import annotations

from typing import Any

from engine.errors import ErrorType, FlowError
from engine.steps.branch import _safe_eval
from engine.templates.renderer import render_template


def execute_loop(step: dict[str, Any], state_data: dict[str, Any]) -> dict[str, Any]:
    items = step.get("items")
    iterable = []
    if items is not None:
        iterable = items if isinstance(items, list) else [items]
    elif "items_var" in step:
        value = state_data.get(step["items_var"], [])
        if not isinstance(value, list):
            raise FlowError(ErrorType.SCHEMA_VIOLATION, f"Loop items_var '{step['items_var']}' must resolve to list", step.get("id"))
        iterable = value

    max_iterations = int(step.get("max_iterations", max(len(iterable), 1)))
    exit_condition = step.get("exit_condition")
    collect_as = step.get("collect_as", "loop_results")
    item_name = step.get("item_name", "item")
    template = step.get("template")

    results: list[Any] = []
    iterations = 0

    while True:
        if iterations >= max_iterations:
            break
        if iterable and iterations >= len(iterable):
            break

        local = dict(state_data)
        current = iterable[iterations] if iterable else iterations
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

"""Step type: loop — iterate over values or execute a nested body per item."""

from __future__ import annotations

from typing import Any, Callable

from engine.errors import ErrorType, FlowError
from engine.steps.branch import _safe_eval
from engine.templates.renderer import render_step_input, render_template


# Sentinel key for early loop break via branch to top-level step
LOOP_BREAK_KEY = "_loop_break"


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
    """Execute a multi-step body loop.

    The body is expected to be ``{"steps": ["step_id_a", "step_id_b", ...]}``
    where each string references a top-level step definition available via the
    step_index built by the runner.

    For each iteration:
      1. Copy outer state + set iterator variables
      2. Walk the body step list sequentially
      3. Execute each referenced step via execute_body (which is runner._execute_nested_step)
      4. Merge step output into local_state so later steps can reference it
      5. Handle branch returns: body→body = jump within body, body→outside = break loop
      6. Collect per-iteration results
    """
    body = step.get("body")
    if not isinstance(body, dict):
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"Loop step '{step.get('id')}' body must be a dict",
            step_id=step.get("id"),
        )

    body_step_ids = body.get("steps", [])
    if not body_step_ids:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"Loop step '{step.get('id')}' body has no 'steps' list",
            step_id=step.get("id"),
        )

    items = _resolve_items(step.get("items"), state_data, step.get("items_var"))
    # If items resolves to empty but we have a numeric items value, expand to range
    if not items and isinstance(step.get("items"), (int, str)):
        try:
            n = int(step.get("items"))
            items = list(range(n))
        except (ValueError, TypeError):
            pass

    iterator = step.get("iterator", step.get("item_name", "item"))
    result_key = step.get("result_key", step.get("collect_as", f"{step.get('id')}_results"))

    # Build body index set for branch target detection
    body_set = set(body_step_ids)

    results: list[dict[str, Any]] = []
    accumulated_state = dict(state_data)

    for index, item in enumerate(items):
        # Set iterator variables for this iteration
        local_state = dict(accumulated_state)
        local_state[iterator] = item
        local_state["loop_index"] = index
        local_state[f"{iterator}_index"] = index

        iter_results: dict[str, Any] = {}
        body_idx = 0

        while body_idx < len(body_step_ids):
            body_step_id = body_step_ids[body_idx]

            # Build the step dict to execute — the body step ID references
            # a top-level step.  The execute_body callback (runner._execute_nested_step)
            # will look it up.  We pass the step_id so the nested executor can
            # resolve it from the runner's step_index.
            body_step = {
                "id": body_step_id,
                "_ref": body_step_id,  # hint for lookup
                "input": {},
            }

            # Render input with current local state (including accumulated outputs)
            body_step["input"] = render_step_input(body_step.get("input", {}), local_state)

            try:
                output = execute_body(body_step, local_state)
            except FlowError:
                raise
            except Exception as exc:
                raise FlowError(
                    error_type=ErrorType.FATAL,
                    message=f"Loop body step '{body_step_id}' failed: {exc}",
                    step_id=body_step_id,
                ) from exc

            # output is a dict from _execute_nested_step
            if isinstance(output, dict):
                # Check for branch goto
                goto_target = output.get("_goto")
                if goto_target:
                    if goto_target in body_set:
                        # Jump within body
                        body_idx = body_step_ids.index(goto_target)
                        continue
                    else:
                        # Target is outside loop body — break out
                        iter_results[body_step_id] = output
                        local_state.update(
                            {k: v for k, v in output.items() if not k.startswith("_")}
                        )
                        accumulated_state.update(local_state)
                        accumulated_state[LOOP_BREAK_KEY] = goto_target
                        results.append(iter_results)
                        return {
                            result_key: results,
                            "iterations": index + 1,
                            LOOP_BREAK_KEY: goto_target,
                        }

                # Merge output into local state for subsequent steps
                iter_results[body_step_id] = output
                local_state.update(output)

            body_idx += 1

        # End of this iteration — accumulate state forward
        accumulated_state.update(local_state)
        results.append(iter_results)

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
                error_type=ErrorType.SCHEMA_VIOLATION,
                message=f"Loop items_var '{items_var}' must resolve to list",
            )
        return value
    return []

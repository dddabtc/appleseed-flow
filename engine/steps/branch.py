"""Step type: branch — conditional routing based on state data."""

from __future__ import annotations

from typing import Any

from engine.errors import ErrorType, FlowError


def execute_branch(
    step: dict[str, Any],
    state_data: dict[str, Any],
) -> str:
    """Evaluate branch conditions against state and return the target step id.

    Conditions are evaluated in order; first match wins.
    An ``else`` condition (no ``if`` key) is the fallback.

    Returns the ``goto`` step id.
    """
    conditions = step.get("conditions", [])
    if not conditions:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"Branch step '{step.get('id')}' has no conditions",
            step_id=step.get("id"),
        )

    for cond in conditions:
        expr = cond.get("if")
        goto = cond.get("goto")

        if not goto:
            raise FlowError(
                error_type=ErrorType.FATAL,
                message=f"Branch condition missing 'goto' in step '{step.get('id')}'",
                step_id=step.get("id"),
            )

        # ``else`` branch — no ``if`` key means always match
        if expr is None and "else" in cond:
            return goto

        if expr is None:
            continue

        try:
            result = _safe_eval(expr, state_data)
        except Exception as exc:
            raise FlowError(
                error_type=ErrorType.SCHEMA_VIOLATION,
                message=f"Branch condition eval failed: '{expr}' — {exc}",
                step_id=step.get("id"),
                retryable=False,
            ) from exc

        if result:
            return goto

    raise FlowError(
        error_type=ErrorType.FATAL,
        message=f"No branch condition matched in step '{step.get('id')}' "
        f"with state keys: {list(state_data.keys())}",
        step_id=step.get("id"),
    )


def _safe_eval(expr: str, variables: dict[str, Any]) -> bool:
    """Evaluate a simple expression with restricted builtins.

    Only allows comparisons, boolean ops, ``in``, ``len()``, ``str()``, ``int()``.
    No imports, no attribute access beyond what's in variables.
    """
    safe_builtins = {
        "len": len,
        "str": str,
        "int": int,
        "float": float,
        "bool": bool,
        "True": True,
        "False": False,
        "None": None,
        "abs": abs,
        "min": min,
        "max": max,
    }

    # Merge state data as local variables
    # Add None defaults for common variables referenced in YAML but not always present
    # This prevents NameError when branch conditions reference output keys that
    # don't exist in the current state (e.g., tool returns different keys than declared).
    defaults = {
        "baseline_stable": variables.get("success", False),  # alias from tool output
        "baseline_score": 0.0,
        "baseline_log": variables.get("stdout", ""),
        "metric_improved": False,
        "primary_delta": 0.0,
        "signal_strength": "noise",
        "has_signal": variables.get("signal_strength", "noise") not in ("noise", "weak", ""),
        "signal_strong": variables.get("signal_strength", "") == "strong",
        "signal_weak": variables.get("signal_strength", "") == "weak",
        "current_round": 0,
        "max_rounds": 1,
        "target_metric_threshold": 0.0,
        "success": False,
    }
    local_ns = {**defaults, **variables, **safe_builtins}

    # Block dangerous patterns
    for forbidden in ("import", "__", "exec", "eval", "compile", "open", "getattr"):
        if forbidden in expr:
            raise ValueError(f"Forbidden token in expression: '{forbidden}'")

    return bool(eval(expr, {"__builtins__": {}}, local_ns))  # noqa: S307

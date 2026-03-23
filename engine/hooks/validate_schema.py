"""Hook: validate step output against declared output schema."""

from __future__ import annotations

from typing import Any

from engine.errors import ErrorType, FlowError


def validate_schema_hook(
    step: dict[str, Any],
    output: dict[str, Any],
) -> dict[str, Any]:
    """Validate *output* against the step's declared output schema.

    For v1, validation is lightweight:
    - Check that all declared output keys are present
    - Check type matches (string, integer, number, array, boolean, object)
    - Check enum constraints

    Returns the output unchanged if valid; raises FlowError(schema_violation) otherwise.
    """
    declared = step.get("output")
    if not declared:
        return output  # No schema declared — pass through

    TYPE_MAP = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "array": list,
        "boolean": bool,
        "object": dict,
    }

    errors: list[str] = []

    for key, spec in declared.items():
        if key not in output:
            errors.append(f"Missing output key: '{key}'")
            continue

        value = output[key]
        expected_type = spec.get("type")
        if expected_type and expected_type in TYPE_MAP:
            py_type = TYPE_MAP[expected_type]
            if not isinstance(value, py_type):
                errors.append(
                    f"Key '{key}': expected {expected_type}, "
                    f"got {type(value).__name__}"
                )

        allowed = spec.get("enum")
        if allowed and value not in allowed:
            errors.append(
                f"Key '{key}': value '{value}' not in enum {allowed}"
            )

    if errors:
        raise FlowError(
            error_type=ErrorType.SCHEMA_VIOLATION,
            message=f"Output validation failed: {'; '.join(errors)}",
            step_id=step.get("id"),
            retryable=True,
        )

    return output

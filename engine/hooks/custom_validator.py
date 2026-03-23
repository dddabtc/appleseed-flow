from __future__ import annotations

from typing import Any, Callable

from engine.errors import ErrorType, FlowError


def custom_validator(step: dict[str, Any], output: dict[str, Any], validator: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
    try:
        valid = validator(output)
    except Exception as exc:
        raise FlowError(ErrorType.SCHEMA_VIOLATION, f'Custom validator crashed: {exc}', step.get('id')) from exc
    if not valid:
        raise FlowError(ErrorType.SCHEMA_VIOLATION, 'Custom validator rejected output', step.get('id'))
    return output

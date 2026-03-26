"""Step type: noop — explicitly record a no-op boundary."""

from __future__ import annotations

from typing import Any


def execute_noop(step: dict[str, Any], state_data: dict[str, Any]) -> dict[str, Any]:
    """Return a stable payload that is easy to assert in tests and logs."""

    return {
        "noop": True,
        "message": step.get("message", "noop"),
        "step_id": step.get("id"),
        "state_keys": sorted(state_data.keys()),
    }

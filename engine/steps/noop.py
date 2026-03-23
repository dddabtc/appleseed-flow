"""Step type: noop — pass through without mutation."""

from __future__ import annotations

from typing import Any


def execute_noop(step: dict[str, Any], state_data: dict[str, Any]) -> dict[str, Any]:
    return {"noop": True, "message": step.get("message", "noop"), "state_keys": sorted(state_data.keys())}

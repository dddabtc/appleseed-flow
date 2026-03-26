"""Step type: checkpoint — explicit state save with label and metadata."""

from __future__ import annotations

from typing import Any


def execute_checkpoint(step: dict[str, Any], state: Any, store: Any) -> dict[str, Any]:
    """Persist the current execution state and emit checkpoint metadata."""

    payload = state.to_dict() if hasattr(state, "to_dict") else dict(state)
    snapshot = {
        "label": step.get("label", step.get("id", "checkpoint")),
        "metadata": step.get("metadata", {}),
        "state": payload,
    }
    store.save_checkpoint(state.execution_id, payload)
    return {"checkpoint": snapshot, "checkpoint_saved": True}

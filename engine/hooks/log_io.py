"""Hook: log step input/output for observability."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

logger = logging.getLogger("appleseed_flow.hooks.log_io")


def log_io_hook(
    step: dict[str, Any],
    phase: str,  # "pre" or "post"
    data: dict[str, Any],
    execution_id: str = "",
    flow_id: str = "",
    duration_ms: float = 0.0,
    tokens_used: int = 0,
    event: str | None = None,
) -> dict[str, Any]:
    """Log step I/O.

    Called twice per step:
    - phase="pre":  data is the rendered input
    - phase="post": data is the step output

    Returns a history entry dict suitable for StateStore.append_history.
    """
    entry = {
        "timestamp": time.time(),
        "execution_id": execution_id,
        "flow_id": flow_id,
        "step_id": step.get("id", "unknown"),
        "step_name": step.get("name", ""),
        "step_type": step.get("type", ""),
        "phase": phase,
        "event": event or f"step_{phase}",
        "duration_ms": duration_ms,
        "tokens_used": tokens_used,
    }

    # Truncate large values for logging (keep full data in the returned entry)
    preview = _truncate(data, max_chars=500)

    if phase == "pre":
        entry["input"] = data
        logger.info(json.dumps({**entry, "input": preview}, default=str, sort_keys=True))
    else:
        entry["output"] = data
        logger.info(json.dumps({**entry, "output": preview}, default=str, sort_keys=True))

    return entry


def _truncate(obj: Any, max_chars: int = 500) -> Any:
    """Truncate string values in a dict for preview logging."""
    if isinstance(obj, str):
        return obj[:max_chars] + "..." if len(obj) > max_chars else obj
    if isinstance(obj, dict):
        return {k: _truncate(v, max_chars) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_truncate(item, max_chars) for item in obj[:10]]
    return obj

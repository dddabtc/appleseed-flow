"""Stdout notification transport."""

from __future__ import annotations

import json
from typing import Any


def send_stdout(message: str, **extra: Any) -> str:
    """Return a serialized stdout payload for callers that want a raw string."""

    payload = {"channel": "stdout", "message": message, **extra}
    return json.dumps(payload, sort_keys=True)


def send_stdout_notification(payload: dict[str, Any]) -> dict[str, Any]:
    """Print a human-readable message to stdout."""

    print(payload.get("message", ""))
    return {"notification_sent": True, "channel": "stdout", "raw": send_stdout(**payload)}

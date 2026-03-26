"""Webhook notification transport."""

from __future__ import annotations

from typing import Any

import httpx


def send_webhook(url: str, payload: dict[str, Any], client: httpx.Client | None = None) -> int:
    """Compatibility wrapper returning only the status code."""

    own = client is None
    client = client or httpx.Client()
    try:
        response = client.post(url, json=payload)
        response.raise_for_status()
        return response.status_code
    finally:
        if own:
            client.close()


def send_webhook_notification(payload: dict[str, Any], client: httpx.Client | None = None) -> dict[str, Any]:
    """POST the payload to a webhook URL."""

    status_code = send_webhook(payload["url"], payload.get("body", payload), client=client)
    return {"notification_sent": True, "status_code": status_code, "channel": "webhook"}

"""Telegram notification transport."""

from __future__ import annotations

from typing import Any

import httpx


def send_telegram(bot_token: str, chat_id: str, text: str, client: httpx.Client | None = None) -> int:
    """Compatibility wrapper returning only the status code."""

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    own = client is None
    client = client or httpx.Client()
    try:
        response = client.post(url, json={"chat_id": chat_id, "text": text})
        response.raise_for_status()
        return response.status_code
    finally:
        if own:
            client.close()


def send_telegram_notification(payload: dict[str, Any], client: httpx.Client | None = None) -> dict[str, Any]:
    """Send a Telegram bot message."""

    status_code = send_telegram(
        payload["bot_token"],
        payload["chat_id"],
        payload["message"],
        client=client,
    )
    return {"notification_sent": True, "status_code": status_code, "channel": "telegram"}

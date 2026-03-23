from __future__ import annotations

from typing import Any

import httpx


def send_webhook(url: str, payload: dict[str, Any], client: httpx.Client | None = None) -> int:
    own = client is None
    client = client or httpx.Client()
    try:
        response = client.post(url, json=payload)
        return response.status_code
    finally:
        if own:
            client.close()

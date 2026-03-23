from __future__ import annotations

from typing import Any

import httpx


def send_telegram(bot_token: str, chat_id: str, text: str, client: httpx.Client | None = None) -> int:
    url = f'https://api.telegram.org/bot{bot_token}/sendMessage'
    own = client is None
    client = client or httpx.Client()
    try:
        response = client.post(url, json={'chat_id': chat_id, 'text': text})
        return response.status_code
    finally:
        if own:
            client.close()

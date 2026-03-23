from __future__ import annotations

import json
from typing import Any


def send_stdout(message: str, **extra: Any) -> str:
    payload = {'channel': 'stdout', 'message': message, **extra}
    return json.dumps(payload, sort_keys=True)

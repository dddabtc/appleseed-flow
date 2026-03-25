"""Direct Ollama LLM adapter with lightweight usage accounting."""

from __future__ import annotations

import logging
import math
from typing import Any

import requests

# Suppress litellm logging in case it's imported elsewhere
logging.getLogger("litellm").setLevel(logging.CRITICAL)
logging.getLogger("LiteLLM").setLevel(logging.CRITICAL)


def _estimate_tokens(text: str) -> int:
    """Estimate token count when the API does not return usage metadata."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _extract_usage(data: dict[str, Any], prompt: str, response_text: str) -> dict[str, int]:
    """Normalize token usage across Ollama response variants."""
    usage = data.get("usage", {})
    prompt_tokens = usage.get("prompt_tokens") or data.get("prompt_eval_count")
    completion_tokens = usage.get("completion_tokens") or data.get("eval_count")

    if prompt_tokens is None:
        prompt_tokens = _estimate_tokens(prompt)
    if completion_tokens is None:
        completion_tokens = _estimate_tokens(response_text)

    total_tokens = usage.get("total_tokens") or (prompt_tokens + completion_tokens)
    return {
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "total_tokens": int(total_tokens),
    }


def create_ollama_adapter(model: str, api_base: str, think: bool = False):
    """Create an adapter function that calls Ollama directly."""
    url = f"{api_base.rstrip('/')}/v1/chat/completions"
    stats = {
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }

    def _record_usage(usage: dict[str, int]) -> None:
        stats["calls"] += 1
        stats["prompt_tokens"] += usage["prompt_tokens"]
        stats["completion_tokens"] += usage["completion_tokens"]
        stats["total_tokens"] += usage["total_tokens"]

    def _call_with_metadata(prompt: str) -> dict[str, Any]:
        payload = {
            "model": model.replace("ollama/", ""),
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        if not think:
            payload["think"] = False
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        usage = _extract_usage(data, prompt, content)
        _record_usage(usage)
        return {"content": content, "usage": usage, "raw_response": data}

    def adapter(prompt: str) -> str:
        return _call_with_metadata(prompt)["content"]

    def snapshot_usage() -> dict[str, int]:
        return dict(stats)

    def reset_usage() -> None:
        for key in stats:
            stats[key] = 0

    adapter.call_with_metadata = _call_with_metadata  # type: ignore[attr-defined]
    adapter.snapshot_usage = snapshot_usage  # type: ignore[attr-defined]
    adapter.reset_usage = reset_usage  # type: ignore[attr-defined]
    return adapter


def wire_ollama(
    model: str = "qwen3.5:9b",
    api_base: str = "http://127.0.0.1:11434",
    think: bool = False,
):
    """Wire Ollama as the global LLM adapter."""
    from engine.steps.llm_call import set_llm_adapter

    adapter = create_ollama_adapter(model=model, api_base=api_base, think=think)
    set_llm_adapter(adapter)
    return adapter

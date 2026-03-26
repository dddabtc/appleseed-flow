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

    def _call_with_metadata(prompt_or_messages: "str | list[dict[str, Any]]") -> dict[str, Any]:
        if isinstance(prompt_or_messages, list):
            messages = prompt_or_messages
            prompt_text = " ".join(
                m.get("content") or "" for m in messages if isinstance(m.get("content"), str)
            )
        else:
            messages = [{"role": "user", "content": prompt_or_messages}]
            prompt_text = prompt_or_messages
        payload = {
            "model": model.replace("ollama/", ""),
            "messages": messages,
            "stream": False,
        }
        if not think:
            payload["think"] = False
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        usage = _extract_usage(data, prompt_text, content)
        _record_usage(usage)
        return {"content": content, "usage": usage, "raw_response": data}

    def adapter(prompt_or_messages: "str | list[dict[str, Any]]") -> str:
        return _call_with_metadata(prompt_or_messages)["content"]

    def chat_with_tools(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Chat completion with optional OpenAI function calling tools.

        Returns dict with:
            - content: str (text response, may be None if tool_calls)
            - tool_calls: list[dict] (each with id, function.name, function.arguments)
            - usage: dict
        """
        payload: dict[str, Any] = {
            "model": model.replace("ollama/", ""),
            "messages": messages,
            "stream": False,
        }
        if not think:
            payload["think"] = False
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        message = data["choices"][0]["message"]
        content = message.get("content")
        raw_tool_calls = message.get("tool_calls") or []

        # Normalize tool_calls to consistent format
        normalized_tool_calls = []
        for tc in raw_tool_calls:
            normalized_tool_calls.append({
                "id": tc.get("id", ""),
                "type": tc.get("type", "function"),
                "function": {
                    "name": tc.get("function", {}).get("name", ""),
                    "arguments": tc.get("function", {}).get("arguments", "{}"),
                },
            })

        # Build usage
        prompt_text = " ".join(
            m.get("content") or "" for m in messages if isinstance(m.get("content"), str)
        )
        usage = _extract_usage(data, prompt_text, content or "")
        _record_usage(usage)

        return {
            "content": content,
            "tool_calls": normalized_tool_calls,
            "usage": usage,
            "raw_response": data,
        }

    def snapshot_usage() -> dict[str, int]:
        return dict(stats)

    def reset_usage() -> None:
        for key in stats:
            stats[key] = 0

    adapter.call_with_metadata = _call_with_metadata  # type: ignore[attr-defined]
    adapter.chat_with_tools = chat_with_tools  # type: ignore[attr-defined]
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

"""OpenAI-compatible LLM adapter for any /v1/chat/completions endpoint.

Works with right.codes, together.ai, openrouter, or any OpenAI-compatible proxy.
"""

from __future__ import annotations

import logging
import math
from typing import Any

import requests

logger = logging.getLogger("appleseed_flow.llm_openai_compat")


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _extract_usage(data: dict[str, Any], prompt: str, response_text: str) -> dict[str, int]:
    usage = data.get("usage", {})
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")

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


def create_openai_compat_adapter(
    model: str,
    api_base: str,
    api_key: str = "",
    timeout: int = 300,
    fallback_api_base: str = "",
    fallback_api_key: str = "",
):
    """Create an adapter for any OpenAI-compatible /v1/chat/completions endpoint.

    Args:
        model: Model name (e.g. "gpt-5.4")
        api_base: Base URL (e.g. "https://www.right.codes/codex/v1")
        api_key: Bearer token for Authorization header
        timeout: Request timeout in seconds
    """
    def _normalize_url(base: str) -> str:
        url = f"{base.rstrip('/')}/chat/completions"
        if "/v1/chat/completions" in base:
            url = base
        elif base.endswith("/v1"):
            url = f"{base}/chat/completions"
        return url

    endpoints = [{"url": _normalize_url(api_base), "api_key": api_key, "label": "primary"}]
    if fallback_api_base:
        endpoints.append({"url": _normalize_url(fallback_api_base), "api_key": fallback_api_key, "label": "fallback"})

    stats = {
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }

    def _headers_for(endpoint_api_key: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if endpoint_api_key:
            headers["Authorization"] = f"Bearer {endpoint_api_key}"
        return headers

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
            "model": model,
            "messages": messages,
            "stream": False,
        }
        last_exc: Exception | None = None
        for endpoint in endpoints:
            try:
                resp = requests.post(
                    endpoint["url"],
                    json=payload,
                    headers=_headers_for(endpoint["api_key"]),
                    timeout=timeout,
                )
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "OpenAI-compat %s endpoint failed for call_with_metadata: %s",
                    endpoint["label"],
                    exc,
                )
        else:
            assert last_exc is not None
            raise last_exc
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
            "model": model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        last_exc: Exception | None = None
        for endpoint in endpoints:
            try:
                resp = requests.post(
                    endpoint["url"],
                    json=payload,
                    headers=_headers_for(endpoint["api_key"]),
                    timeout=timeout,
                )
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "OpenAI-compat %s endpoint failed for chat_with_tools: %s",
                    endpoint["label"],
                    exc,
                )
        else:
            assert last_exc is not None
            raise last_exc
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

        # Build usage from a pseudo-prompt for accounting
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


def wire_openai_compat(
    model: str,
    api_base: str,
    api_key: str = "",
    timeout: int = 300,
    fallback_api_base: str = "",
    fallback_api_key: str = "",
):
    """Wire an OpenAI-compatible endpoint as the global LLM adapter."""
    from engine.steps.llm_call import set_llm_adapter

    adapter = create_openai_compat_adapter(
        model=model,
        api_base=api_base,
        api_key=api_key,
        timeout=timeout,
        fallback_api_base=fallback_api_base,
        fallback_api_key=fallback_api_key,
    )
    set_llm_adapter(adapter)
    return adapter

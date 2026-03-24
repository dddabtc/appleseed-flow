"""LiteLLM adapter for Atlas Flow engine.

Provides a callable adapter that wraps litellm.completion() and
registers it via set_llm_adapter().
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

logger = logging.getLogger("atlas_flow.llm_litellm")


def create_litellm_adapter(
    model: str | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
    think: bool | None = None,
    **kwargs: Any,
) -> Any:
    """Create an LLM adapter function using litellm.

    Args:
        model: Model identifier (e.g., "gpt-4o", "claude-sonnet-4-20250514").
               Falls back to LLM_MODEL env var, then "gpt-4o-mini".
        api_base: Optional API base URL.
        api_key: Optional API key.
        temperature: Sampling temperature.
        max_tokens: Maximum tokens to generate.
        think: If False, disable thinking/reasoning (for Ollama thinking models).
               If True, enable thinking. If None, use model default.
        **kwargs: Additional litellm.completion() parameters.

    Returns:
        A callable (prompt: str) -> str suitable for set_llm_adapter().
    """
    import litellm

    resolved_model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")

    def adapter(prompt: str) -> str:
        messages = [{"role": "user", "content": prompt}]
        call_kwargs: dict[str, Any] = {
            "model": resolved_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs,
        }
        if api_base:
            call_kwargs["api_base"] = api_base
        if api_key:
            call_kwargs["api_key"] = api_key
        if think is not None:
            call_kwargs["think"] = think

        try:
            response = litellm.completion(**call_kwargs)
            content = response.choices[0].message.content or ""
            logger.info(
                "LLM call: model=%s tokens=%s",
                resolved_model,
                getattr(response, "usage", "unknown"),
            )
            return content
        except Exception as exc:
            logger.error("LLM call failed: %s", exc)
            raise

    return adapter


def wire_litellm(
    model: str | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
    think: bool | None = None,
    **kwargs: Any,
) -> None:
    """Wire litellm as the global LLM adapter.

    Convenience function that creates the adapter and registers it.
    """
    from engine.steps.llm_call import set_llm_adapter

    adapter = create_litellm_adapter(
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        think=think,
        **kwargs,
    )
    set_llm_adapter(adapter)
    logger.info("LiteLLM adapter wired (model=%s)", model or os.environ.get("LLM_MODEL", "gpt-4o-mini"))

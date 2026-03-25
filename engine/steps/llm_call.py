"""Step type: llm — invoke an LLM via adapter (stub for v1)."""

from __future__ import annotations

from typing import Any, Callable, Optional

from engine.errors import ErrorType, FlowError

# LLM adapter: (prompt: str) → str
# In v1 this is a simple callable; v2 will use the full LLMAdapter protocol.
LLMFunction = Callable[[str], str]

_llm_adapter: Optional[LLMFunction] = None


def set_llm_adapter(func: LLMFunction) -> None:
    """Register the LLM adapter function."""
    global _llm_adapter
    _llm_adapter = func


def get_llm_adapter() -> Optional[LLMFunction]:
    """Get the current LLM adapter."""
    return _llm_adapter


def get_chat_with_tools() -> Optional[Callable]:
    """Get the chat_with_tools function from the current LLM adapter.

    Returns None if the adapter does not support function calling.
    """
    if _llm_adapter is None:
        return None
    return getattr(_llm_adapter, "chat_with_tools", None)


def execute_llm_call(
    step: dict[str, Any],
    state_data: dict[str, Any],
    rendered_prompt: str,
) -> dict[str, Any]:
    """Execute an LLM step.

    Takes the already-rendered prompt, sends to adapter, returns output dict.
    The output is a single key "response" with the raw LLM text,
    plus any keys declared in the step's output schema (best-effort parse).
    """
    if _llm_adapter is None:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message="No LLM adapter registered. Call set_llm_adapter() first.",
            step_id=step.get("id"),
        )

    try:
        response = _llm_adapter(rendered_prompt)
    except Exception as exc:
        raise FlowError(
            error_type=ErrorType.classify(exc),
            message=f"LLM call failed: {exc}",
            step_id=step.get("id"),
            retryable=True,
        ) from exc

    if not isinstance(response, str):
        raise FlowError(
            error_type=ErrorType.SCHEMA_VIOLATION,
            message=f"LLM adapter must return str, got {type(response).__name__}",
            step_id=step.get("id"),
        )

    # Build output dict — always include raw response
    output = {"response": response}

    # If the step declares a single output key, map the response to it
    declared_output = step.get("output", {})
    if len(declared_output) == 1:
        key = next(iter(declared_output))
        output[key] = response

    return output

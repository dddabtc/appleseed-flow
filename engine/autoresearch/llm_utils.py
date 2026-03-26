"""Autoresearch LLM helpers built on the engine's existing adapter wiring."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, Callable

from engine.steps.llm_call import get_llm_adapter


@dataclass
class LLMPricing:
    """Simple token pricing used for autoresearch budget estimates."""

    input_per_m_tokens: float = 15.0
    output_per_m_tokens: float = 75.0


@dataclass
class LLMUsage:
    """Normalized usage snapshot for one or more LLM calls."""

    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def ensure_llm_adapter(
    llm_url: str | None = None,
    llm_model: str | None = None,
    think: bool = False,
) -> Callable[[str], str]:
    """Return the active adapter, wiring Ollama if needed."""
    adapter = get_llm_adapter()
    if adapter is not None:
        return adapter
    if not llm_url or not llm_model:
        raise RuntimeError("LLM adapter is not wired and no llm_url/llm_model were provided")

    from engine.llm_ollama import wire_ollama

    return wire_ollama(model=llm_model, api_base=llm_url, think=think)


def snapshot_usage(adapter: Callable[[str], str] | None) -> dict[str, int]:
    """Snapshot adapter usage if the adapter exposes usage counters."""
    if adapter is None:
        return {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    snapshot = getattr(adapter, "snapshot_usage", None)
    if callable(snapshot):
        return dict(snapshot())
    return {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def usage_delta(
    before: dict[str, int],
    after: dict[str, int],
    pricing: LLMPricing | None = None,
) -> LLMUsage:
    """Convert two snapshots into a normalized delta with estimated cost."""
    pricing = pricing or LLMPricing()
    usage = LLMUsage(
        calls=max(0, after.get("calls", 0) - before.get("calls", 0)),
        prompt_tokens=max(0, after.get("prompt_tokens", 0) - before.get("prompt_tokens", 0)),
        completion_tokens=max(0, after.get("completion_tokens", 0) - before.get("completion_tokens", 0)),
        total_tokens=max(0, after.get("total_tokens", 0) - before.get("total_tokens", 0)),
    )
    usage.cost_usd = (
        usage.prompt_tokens * pricing.input_per_m_tokens
        + usage.completion_tokens * pricing.output_per_m_tokens
    ) / 1_000_000
    return usage


def call_json(
    prompt: str,
    *,
    llm_url: str | None = None,
    llm_model: str | None = None,
    think: bool = False,
    pricing: LLMPricing | None = None,
    max_attempts: int = 2,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call the wired adapter and parse a JSON object response."""
    adapter = ensure_llm_adapter(llm_url=llm_url, llm_model=llm_model, think=think)
    pricing = pricing or LLMPricing()
    last_text = ""
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        effective_prompt = prompt
        if attempt > 1:
            effective_prompt = (
                f"{prompt}\n\n"
                "Return only one valid JSON object. Do not include prose, markdown, or code fences."
            )
        before = snapshot_usage(adapter)
        metadata_call = getattr(adapter, "call_with_metadata", None)
        if callable(metadata_call):
            payload = metadata_call(effective_prompt)
            raw_text = payload["content"]
            usage = payload.get("usage", {})
            usage_info = usage_delta(
                {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                {
                    "calls": 1,
                    "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                    "completion_tokens": int(usage.get("completion_tokens", 0)),
                    "total_tokens": int(usage.get("total_tokens", 0)),
                },
                pricing=pricing,
            )
        else:
            raw_text = adapter(effective_prompt)
            usage_info = usage_delta(before, snapshot_usage(adapter), pricing=pricing)

        last_text = raw_text
        try:
            parsed = parse_json_object(raw_text)
            return parsed, {"raw_response": raw_text, "usage": usage_info.to_dict()}
        except ValueError as exc:
            last_error = str(exc)

    raise ValueError(f"Failed to parse JSON response: {last_error}. Raw response: {last_text[:500]}")


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse the first JSON object found in a model response."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        parts = cleaned.split("```")
        if len(parts) >= 3:
            cleaned = parts[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
            cleaned = cleaned.strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("response does not contain a JSON object") from None
        parsed = json.loads(cleaned[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError(f"expected JSON object, got {type(parsed).__name__}")
    return parsed

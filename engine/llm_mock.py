"""Mock LLM adapter for smoke testing.

Returns canned JSON responses based on step context keywords in the prompt.
Used with --mock-llm flag for testing flows without API keys.
"""

from __future__ import annotations

import json
import logging
import math
from typing import Any

logger = logging.getLogger("appleseed_flow.llm_mock")

# Canned responses keyed by keyword match in prompt
_MOCK_RESPONSES = {
    "select": json.dumps({
        "hypothesis_id": "H1",
        "hypothesis": "baseline approach works",
        "rationale": "Starting with the simplest approach for testing",
        "expected_direction": "baseline performance",
        "change_description": "no change",
    }),
    "analysis": json.dumps({
        "metric_improved": True,
        "primary_delta": 0.85,
        "slice_results": {"overall": "improved"},
        "failure_distribution": {"retrieval_miss": 2, "generation_error": 1},
        "signal_strength": "strong",
        "sample_sizes": {"overall": 100},
        "recommended_next_move": "accept current change",
        "evidence_summary": "strong signal, metrics improved above threshold",
    }),
    "sota": json.dumps({
        "promising_ideas": [],
        "scan_summary": "nothing relevant found for testing",
    }),
    "report": "# Final Report\n\n## Executive Summary\nTest run completed successfully.\n\n## Methodology\n1 round, telescope method.\n\n## Key Findings\nBaseline works.\n\n## Recommendations\nContinue with H2.\n\n## Lessons Learned\nRunner works correctly.\n\n## Appendix\nRound 0: ACCEPT (delta=0.85)",
    "telescope": json.dumps({
        "coarse_score": 0.82,
        "fine_score": 0.85,
        "scale_score": 0.85,
        "stable": True,
        "best_config": "default",
    }),
}


def create_mock_llm_adapter() -> Any:
    """Create a mock adapter that returns canned responses."""
    stats = {
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }

    def _estimate_tokens(text: str) -> int:
        if not text:
            return 0
        return max(1, math.ceil(len(text) / 4))

    def _record(prompt: str, response: str) -> dict[str, Any]:
        usage = {
            "prompt_tokens": _estimate_tokens(prompt),
            "completion_tokens": _estimate_tokens(response),
        }
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
        stats["calls"] += 1
        stats["prompt_tokens"] += usage["prompt_tokens"]
        stats["completion_tokens"] += usage["completion_tokens"]
        stats["total_tokens"] += usage["total_tokens"]
        return {"content": response, "usage": usage}

    def _call_with_metadata(prompt: str) -> dict[str, Any]:
        prompt_lower = prompt.lower()
        for keyword, response in _MOCK_RESPONSES.items():
            if keyword in prompt_lower:
                logger.info("Mock LLM: matched keyword '%s'", keyword)
                return _record(prompt, response)
        # Default response
        logger.info("Mock LLM: no keyword match, returning default")
        response = json.dumps({"result": "mock_response", "prompt_snippet": prompt[:100]})
        return _record(prompt, response)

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


def wire_mock_llm() -> None:
    """Wire mock adapter as the global LLM adapter."""
    from engine.steps.llm_call import set_llm_adapter

    adapter = create_mock_llm_adapter()
    set_llm_adapter(adapter)
    logger.info("Mock LLM adapter wired")

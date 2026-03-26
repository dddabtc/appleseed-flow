from __future__ import annotations

from typing import Any

from engine.errors import ErrorType, FlowError


def output_guardrail(step: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    banned_terms = step.get('output_guardrail', {}).get('banned_terms', [])
    text = ' '.join(str(v) for v in output.values())
    for term in banned_terms:
        if term in text:
            raise FlowError(ErrorType.SCHEMA_VIOLATION, f"Output guardrail blocked banned term: {term}", step.get('id'))
    return output

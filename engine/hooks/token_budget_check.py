from __future__ import annotations

from typing import Any

from engine.errors import BudgetExceededError


def token_budget_check(state: Any, max_cost_usd: float | None, warn_at_pct: int = 80, track_by: list[str] | None = None, model: str | None = None, step_id: str | None = None) -> dict:
    track_by = track_by or ['flow']
    spent = getattr(state, 'cost_usd', 0.0)
    warning = bool(max_cost_usd and spent >= (max_cost_usd * warn_at_pct / 100))
    if max_cost_usd is not None and spent >= max_cost_usd:
        raise BudgetExceededError(spent=spent, limit=max_cost_usd, step_id=step_id)
    return {
        'warning': warning,
        'spent_usd': spent,
        'track': {
            'flow': getattr(state, 'flow_id', None) if 'flow' in track_by else None,
            'step': step_id if 'step' in track_by else None,
            'model': model if 'model' in track_by else None,
        },
    }

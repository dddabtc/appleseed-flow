"""Acceptance Gates — autoresearch decision logic.

Implements the three-outcome acceptance gate from the practical-autoresearch
methodology (§6, §20):
- ACCEPT: Metric improved, slices OK, confirmation passes.
- REJECT: Regression detected or threshold not met.
- EXPLORE: Weak signal, directionally interesting, needs more data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class GateDecision:
    """Result of an acceptance gate evaluation."""
    verdict: str  # "ACCEPT", "REJECT", "EXPLORE"
    confidence: str  # "high", "medium", "low"
    reason: str
    details: dict[str, Any]


def acceptance_gate(
    current_score: float,
    baseline_score: float,
    target_threshold: float,
    pass_rate: float,
    failure_distribution: dict[str, int] | None = None,
    signal_strength: str = "moderate",
    recommended_next_move: str | None = None,
    consecutive_rejects: int = 0,
    consecutive_accepts: int = 0,
    regression_reject_threshold: float = 0.05,
) -> GateDecision:
    """Three-outcome acceptance gate (§20).

    Args:
        current_score: Current round's primary metric score.
        baseline_score: Baseline score to compare against.
        target_threshold: Minimum improvement to accept.
        pass_rate: Pass rate for the current round (0.0-1.0).
        failure_distribution: Dict of failure_category → count.
        signal_strength: "strong", "moderate", "weak", or "noise".
        recommended_next_move: LLM recommendation from deep analysis.
        consecutive_rejects: Number of consecutive REJECTs.
        consecutive_accepts: Number of consecutive ACCEPTs.
        regression_reject_threshold: Reject if regression exceeds this absolute delta.

    Returns:
        GateDecision with verdict, confidence, and reason.
    """
    delta = current_score - baseline_score
    failure_distribution = failure_distribution or {}

    # Plateau detection (§12): 2+ consecutive rejects → stop
    if consecutive_rejects >= 2:
        return GateDecision(
            verdict="REJECT",
            confidence="high",
            reason=f"Plateau detected: {consecutive_rejects} consecutive REJECTs. Stop and re-open assumptions.",
            details={
                "delta": delta,
                "consecutive_rejects": consecutive_rejects,
                "recommendation": "SOTA scan → re-open assumptions",
            },
        )

    # Acceptance criteria (§20)
    if delta >= target_threshold and signal_strength != "noise":
        confidence = "high" if signal_strength == "strong" else "medium"
        return GateDecision(
            verdict="ACCEPT",
            confidence=confidence,
            reason=f"Metric improved by {delta:.4f} (>= {target_threshold}). Signal: {signal_strength}.",
            details={
                "delta": delta,
                "signal_strength": signal_strength,
                "pass_rate": pass_rate,
            },
        )

    # Rejection criteria
    if delta < 0 or signal_strength == "noise":
        # Check if it's a regression
        if delta <= -regression_reject_threshold:
            return GateDecision(
                verdict="REJECT",
                confidence="high",
                reason=f"Regression detected: delta={delta:.4f}. Rolling back.",
                details={
                    "delta": delta,
                    "regression": True,
                    "regression_reject_threshold": regression_reject_threshold,
                    "recommendation": "Rollback, sample failures, refine hypothesis",
                },
            )
        return GateDecision(
            verdict="REJECT",
            confidence="medium",
            reason=f"No improvement: delta={delta:.4f}. Signal: {signal_strength}.",
            details={
                "delta": delta,
                "signal_strength": signal_strength,
                "recommended_next_move": recommended_next_move,
            },
        )

    # Explore criteria: weak signal, directionally interesting
    if delta >= 0 and signal_strength in ("weak", "moderate"):
        return GateDecision(
            verdict="EXPLORE",
            confidence="low",
            reason=f"Weak positive signal: delta={delta:.4f}. Needs more data.",
            details={
                "delta": delta,
                "signal_strength": signal_strength,
                "recommendation": recommended_next_move or "Gather more data, refine approach",
            },
        )

    # Default: explore
    return GateDecision(
        verdict="EXPLORE",
        confidence="low",
        reason=f"Ambiguous result: delta={delta:.4f}, signal={signal_strength}.",
        details={"delta": delta, "signal_strength": signal_strength},
    )


def check_stop_condition(
    current_round: int,
    max_rounds: int,
    gate_decisions: list[GateDecision],
    current_score: float,
    target_threshold: float,
    baseline_score: float,
) -> tuple[bool, str]:
    """Check whether the autoresearch loop should stop.

    Args:
        current_round: Current round number (0-indexed).
        max_rounds: Maximum number of rounds.
        gate_decisions: List of GateDecision from previous rounds.
        current_score: Current best score.
        target_threshold: Target metric threshold.
        baseline_score: Original baseline score.

    Returns:
        (should_stop, reason) tuple.
    """
    # Target reached
    if current_score - baseline_score >= target_threshold:
        return True, f"Target reached: score={current_score:.4f}, threshold met"

    # Max rounds
    if current_round >= max_rounds:
        return True, f"Max rounds ({max_rounds}) reached"

    # Plateau: 2+ consecutive rejects
    consecutive_rejects = 0
    for d in reversed(gate_decisions):
        if d.verdict == "REJECT":
            consecutive_rejects += 1
        else:
            break
    if consecutive_rejects >= 2:
        return True, f"Plateau: {consecutive_rejects} consecutive REJECTs"

    return False, "Continue"

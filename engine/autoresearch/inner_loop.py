"""Inner Loop — autoresearch round orchestration.

Orchestrates the smoke → poc → full progression for each autoresearch
round. Tracks scores per round and manages the experiment ledger.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition
from engine.autoresearch.failure_classifier import classify_failure, classify_batch


@dataclass
class RoundResult:
    """Result of one autoresearch round."""
    round_num: int
    smoke_score: float | None = None
    poc_score: float | None = None
    full_score: float | None = None
    gate_decision: GateDecision | None = None
    failure_distribution: dict[str, int] = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExperimentState:
    """Tracks the full autoresearch experiment state."""
    baseline_score: float = 0.0
    current_score: float = 0.0
    rounds: list[RoundResult] = field(default_factory=list)
    accept_count: int = 0
    reject_count: int = 0
    explore_count: int = 0
    start_time: float = field(default_factory=time.time)

    def gate_decisions(self) -> list[GateDecision]:
        return [r.gate_decision for r in self.rounds if r.gate_decision]


class InnerLoop:
    """Orchestrate the smoke → poc → full inner loop.

    Usage:
        loop = InnerLoop(baseline_score=0.65, target_threshold=0.05)
        loop.run_round(round_num=0, evaluate_fn=my_eval_fn)
    """

    def __init__(
        self,
        baseline_score: float,
        target_threshold: float,
        max_rounds: int = 20,
        project_dir: str = ".",
        ledger_path: str | None = None,
    ):
        self.state = ExperimentState(
            baseline_score=baseline_score,
            current_score=baseline_score,
        )
        self.target_threshold = target_threshold
        self.max_rounds = max_rounds
        self.project_dir = Path(project_dir)
        self.ledger_path = Path(ledger_path) if ledger_path else self.project_dir / "ledger.jsonl"

    def run_round(
        self,
        round_num: int,
        evaluate_fn: Any,
        hypothesis: dict[str, Any] | None = None,
    ) -> RoundResult:
        """Execute one autoresearch round.

        Args:
            round_num: Round number (0-indexed).
            evaluate_fn: Callable(task_subset, mode) → (score, details).
            hypothesis: Selected hypothesis for this round.

        Returns:
            RoundResult with scores and gate decision.
        """
        start = time.time()
        result = RoundResult(round_num=round_num)

        # Phase 1: Smoke (5 tasks)
        smoke_score, smoke_details = evaluate_fn(count=5, mode="smoke", hypothesis=hypothesis)
        result.smoke_score = smoke_score
        result.details["smoke"] = smoke_details

        if smoke_score is None or smoke_score == 0.0:
            result.gate_decision = GateDecision(
                verdict="REJECT",
                confidence="high",
                reason="Smoke test failed (0/5 or error)",
                details={"phase": "smoke"},
            )
            self._record_round(result)
            return result

        # Phase 2: POC (20 tasks)
        poc_score, poc_details = evaluate_fn(count=20, mode="poc", hypothesis=hypothesis)
        result.poc_score = poc_score
        result.details["poc"] = poc_details

        # Check poc → full gate
        poc_delta = poc_score - self.state.baseline_score
        if poc_delta < -self.target_threshold:  # regression > threshold
            result.gate_decision = GateDecision(
                verdict="REJECT",
                confidence="high",
                reason=f"POC regression: delta={poc_delta:.4f}",
                details={"phase": "poc", "delta": poc_delta},
            )
            self._record_round(result)
            return result

        # Phase 3: Full (all tasks)
        full_score, full_details = evaluate_fn(count=None, mode="full", hypothesis=hypothesis)
        result.full_score = full_score
        result.details["full"] = full_details

        # Failure classification
        if "failure_classification" in full_details:
            result.failure_distribution = full_details["failure_classification"].get("category_counts", {})
        elif "task_results" in full_details:
            # Fallback: extract classify-compatible tuples from task_results
            classify_input = [
                (tr.get("label", ""), tr.get("_task_data", {}), tr.get("_tool_calls", []))
                for tr in full_details["task_results"]
            ]
            batch_result = classify_batch(classify_input)
            result.failure_distribution = batch_result.get("category_counts", {})

        # Acceptance gate
        consecutive_rejects = sum(
            1 for r in reversed(self.state.rounds)
            if r.gate_decision and r.gate_decision.verdict == "REJECT"
        )
        consecutive_accepts = sum(
            1 for r in reversed(self.state.rounds)
            if r.gate_decision and r.gate_decision.verdict == "ACCEPT"
        )

        decision = acceptance_gate(
            current_score=full_score,
            baseline_score=self.state.baseline_score,
            target_threshold=self.target_threshold,
            pass_rate=full_score,
            failure_distribution=result.failure_distribution,
            signal_strength=self._assess_signal(full_score, smoke_score, poc_score),
            consecutive_rejects=consecutive_rejects,
            consecutive_accepts=consecutive_accepts,
        )
        result.gate_decision = decision

        # Update state
        if decision.verdict == "ACCEPT":
            self.state.current_score = full_score
            self.state.accept_count += 1
        elif decision.verdict == "REJECT":
            self.state.reject_count += 1
        else:
            self.state.explore_count += 1

        result.elapsed_seconds = time.time() - start
        self._record_round(result)
        return result

    def should_stop(self) -> tuple[bool, str]:
        """Check if the experiment should stop."""
        return check_stop_condition(
            current_round=len(self.state.rounds),
            max_rounds=self.max_rounds,
            gate_decisions=self.state.gate_decisions(),
            current_score=self.state.current_score,
            target_threshold=self.target_threshold,
            baseline_score=self.state.baseline_score,
        )

    def _assess_signal(
        self,
        full_score: float,
        smoke_score: float | None,
        poc_score: float | None,
    ) -> str:
        """Assess signal strength across the three phases."""
        scores = [s for s in [smoke_score, poc_score, full_score] if s is not None]
        if not scores:
            return "noise"

        delta = full_score - self.state.baseline_score
        variance = max(scores) - min(scores) if len(scores) > 1 else 0

        if delta >= self.target_threshold:
            return "strong"
        elif delta > 0 and variance < 0.1:
            return "moderate"
        elif delta > 0:
            return "weak"
        else:
            return "noise"

    def _record_round(self, result: RoundResult) -> None:
        """Record round result to ledger and state."""
        self.state.rounds.append(result)

        # Append to ledger
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "round": result.round_num,
            "timestamp": time.time(),
            "smoke_score": result.smoke_score,
            "poc_score": result.poc_score,
            "full_score": result.full_score,
            "verdict": result.gate_decision.verdict if result.gate_decision else "N/A",
            "confidence": result.gate_decision.confidence if result.gate_decision else "N/A",
            "reason": result.gate_decision.reason if result.gate_decision else "",
            "elapsed_seconds": result.elapsed_seconds,
            "failure_distribution": result.failure_distribution,
        }
        with self.ledger_path.open("a") as f:
            f.write(json.dumps(entry) + "\n")

    def summary(self) -> dict[str, Any]:
        """Get experiment summary."""
        return {
            "baseline_score": self.state.baseline_score,
            "current_score": self.state.current_score,
            "improvement": self.state.current_score - self.state.baseline_score,
            "total_rounds": len(self.state.rounds),
            "accepts": self.state.accept_count,
            "rejects": self.state.reject_count,
            "explores": self.state.explore_count,
            "elapsed_total": time.time() - self.state.start_time,
        }

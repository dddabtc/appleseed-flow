"""Inner loop for the SOPBench autoresearch runner."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition
from engine.autoresearch.experiment_artifacts import finalize_experiment_dir, init_experiment_dir
from engine.autoresearch.failure_classifier import classify_batch
from engine.autoresearch.llm_utils import LLMPricing, call_json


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
    cost_usd: float = 0.0
    llm_usage: dict[str, Any] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def coarse_score(self) -> float | None:
        """Backward compat alias for smoke_score."""
        return self.smoke_score

    @property
    def fine_score(self) -> float | None:
        """Backward compat alias for poc_score."""
        return self.poc_score


@dataclass
class ExperimentState:
    """Tracks the full autoresearch experiment state."""

    baseline_score: float = 0.0
    current_score: float = 0.0
    rounds: list[RoundResult] = field(default_factory=list)
    accept_count: int = 0
    reject_count: int = 0
    explore_count: int = 0
    total_cost_usd: float = 0.0
    start_time: float = field(default_factory=time.time)

    def gate_decisions(self) -> list[GateDecision]:
        return [round_result.gate_decision for round_result in self.rounds if round_result.gate_decision]


class InnerLoop:
    """Implements the Python equivalent of the YAML autoresearch flow."""

    PHASE_SIZES = {"smoke": 5, "poc": 20, "full": None}

    def __init__(
        self,
        baseline_score: float,
        target_threshold: float,
        max_rounds: int = 20,
        project_dir: str = ".",
        ledger_path: str | None = None,
        llm_url: str | None = None,
        llm_model: str | None = None,
        think: bool = False,
        max_cost_usd: float | None = None,
        pricing: LLMPricing | None = None,
        regression_reject_threshold: float = 0.05,
        benchmark_name: str | None = None,
        phase_sizes: dict[str, int | None] | None = None,
        stop_after_phase: str | None = None,
    ):
        self.state = ExperimentState(
            baseline_score=baseline_score,
            current_score=baseline_score,
        )
        self.target_threshold = target_threshold
        self.max_rounds = max_rounds
        self.project_dir = Path(project_dir)
        self.ledger_path = Path(ledger_path) if ledger_path else self.project_dir / "ledger.jsonl"
        self.llm_url = llm_url
        self.llm_model = llm_model
        self.think = think
        self.max_cost_usd = max_cost_usd
        self.pricing = pricing or LLMPricing()
        self.regression_reject_threshold = regression_reject_threshold
        self.benchmark_name = benchmark_name or self.project_dir.name or "benchmark"
        self.phase_sizes = dict(self.PHASE_SIZES)
        if phase_sizes:
            self.phase_sizes.update(phase_sizes)
        self.stop_after_phase = stop_after_phase

    def run_round(
        self,
        round_num: int,
        evaluate_fn: Any,
        hypothesis: dict[str, Any] | None = None,
    ) -> RoundResult:
        """Execute one autoresearch round."""
        start = time.time()
        result = RoundResult(round_num=round_num, llm_usage=self._empty_usage())
        result.details["hypothesis"] = hypothesis or {}
        result.details["phase_scores"] = {}
        result.details["phase_analyses"] = {}

        artifact_config = {
            "project_dir": str(self.project_dir),
            "benchmark": self.benchmark_name,
            "round_id": round_num,
            "baseline_score": self.state.baseline_score,
            "target_threshold": self.target_threshold,
            "llm_url": self.llm_url,
            "llm_model": self.llm_model,
            "think": self.think,
            "max_rounds": self.max_rounds,
        }
        experiment_dir = init_experiment_dir(
            benchmark=self.benchmark_name,
            round_id=round_num,
            hypothesis=hypothesis or {},
            config=artifact_config,
        )
        result.details["experiment_dir"] = str(experiment_dir)
        result.details["artifact_config"] = artifact_config
        if hasattr(evaluate_fn, "set_artifact_dir"):
            evaluate_fn.set_artifact_dir(experiment_dir)

        selection_usage = ((hypothesis or {}).get("selection_metadata") or {}).get("usage", {})
        self._add_usage(result, selection_usage)
        if selection_usage:
            result.details["hypothesis_selection"] = (hypothesis or {}).get("selection_metadata", {})
        self._budget_gate(result, phase="hypothesis_selection")

        smoke_score, smoke_details = evaluate_fn(
            count=self.phase_sizes["smoke"],
            mode="smoke",
            hypothesis=hypothesis,
        )
        result.smoke_score = smoke_score
        result.details["smoke"] = smoke_details
        result.details["phase_scores"]["smoke"] = smoke_score
        self._add_usage(result, smoke_details.get("llm_usage"))
        self._budget_gate(result, phase="smoke")

        smoke_analysis, smoke_usage = self._analyze_phase(
            phase="smoke",
            hypothesis=hypothesis or {},
            score=smoke_score,
            details=smoke_details,
        )
        result.details["phase_analyses"]["smoke"] = smoke_analysis
        self._add_usage(result, smoke_usage)
        self._budget_gate(result, phase="smoke_analysis")

        stop_after_phase = False
        stopped_at = None
        if smoke_score is None or smoke_score == 0.0:
            stop_after_phase = True
            stopped_at = "smoke"
        elif not smoke_analysis.get("has_signal", smoke_score > self.state.baseline_score):
            stop_after_phase = True
            stopped_at = "smoke"
        elif smoke_analysis.get("recommendation") == "abort":
            stop_after_phase = True
            stopped_at = "smoke"

        if self.stop_after_phase == "smoke":
            stop_after_phase = True
            stopped_at = "smoke"

        if not stop_after_phase:
            poc_score, poc_details = evaluate_fn(
                count=self.phase_sizes["poc"],
                mode="poc",
                hypothesis=hypothesis,
            )
            result.poc_score = poc_score
            result.details["poc"] = poc_details
            result.details["phase_scores"]["poc"] = poc_score
            self._add_usage(result, poc_details.get("llm_usage"))
            self._budget_gate(result, phase="poc")

            poc_analysis, poc_usage = self._analyze_phase(
                phase="poc",
                hypothesis=hypothesis or {},
                score=poc_score,
                details=poc_details,
                smoke_analysis=smoke_analysis,
            )
            result.details["phase_analyses"]["poc"] = poc_analysis
            self._add_usage(result, poc_usage)
            self._budget_gate(result, phase="poc_analysis")

            if poc_analysis.get("recommendation") == "abort":
                stop_after_phase = True
                stopped_at = "poc"
            elif not poc_analysis.get("viable_for_scale", poc_score >= self.state.baseline_score):
                stop_after_phase = True
                stopped_at = "poc"

        if self.stop_after_phase == "poc" and not stop_after_phase:
            stop_after_phase = True
            stopped_at = "poc"

        if not stop_after_phase:
            full_score, full_details = evaluate_fn(
                count=self.phase_sizes["full"],
                mode="full",
                hypothesis=hypothesis,
            )
            result.full_score = full_score
            result.details["full"] = full_details
            result.details["phase_scores"]["full"] = full_score
            self._add_usage(result, full_details.get("llm_usage"))
            self._budget_gate(result, phase="full")
            result.failure_distribution = self._extract_failure_distribution(full_details)
        else:
            last_phase_details = result.details.get(stopped_at or "smoke", {})
            result.failure_distribution = self._extract_failure_distribution(last_phase_details)

        telescope_summary, telescope_usage = self._summarize_telescope(result, stopped_at=stopped_at)
        result.details["telescope_summary"] = telescope_summary
        self._add_usage(result, telescope_usage)
        self._budget_gate(result, phase="telescope_summary")

        deep_analysis, analysis_usage = self._deep_analysis(result, hypothesis or {})
        result.details["deep_analysis"] = deep_analysis
        self._add_usage(result, analysis_usage)
        self._budget_gate(result, phase="deep_analysis")

        current_score = result.full_score
        if current_score is None:
            current_score = telescope_summary.get("final_score")
        if current_score is None:
            current_score = result.poc_score if result.poc_score is not None else (result.smoke_score or 0.0)

        consecutive_rejects = sum(
            1 for previous in reversed(self.state.rounds)
            if previous.gate_decision and previous.gate_decision.verdict == "REJECT"
        )
        consecutive_accepts = sum(
            1 for previous in reversed(self.state.rounds)
            if previous.gate_decision and previous.gate_decision.verdict == "ACCEPT"
        )

        result.gate_decision = acceptance_gate(
            current_score=current_score,
            baseline_score=self.state.baseline_score,
            target_threshold=self.target_threshold,
            pass_rate=current_score,
            failure_distribution=result.failure_distribution,
            signal_strength=deep_analysis.get("signal_strength", telescope_summary.get("signal_strength", "noise")),
            recommended_next_move=deep_analysis.get("recommended_next_move"),
            consecutive_rejects=consecutive_rejects,
            consecutive_accepts=consecutive_accepts,
            regression_reject_threshold=self.regression_reject_threshold,
        )
        if result.details.get("budget_exceeded"):
            result.gate_decision = self._budget_reject(result)

        sota_scan, sota_usage = self._sota_scan(result, hypothesis or {})
        result.details["sota_scan"] = sota_scan
        self._add_usage(result, sota_usage)
        self._budget_gate(result, phase="sota_scan")
        if result.details.get("budget_exceeded"):
            result.gate_decision = self._budget_reject(result)

        if result.gate_decision.verdict == "ACCEPT":
            self.state.current_score = current_score
            self.state.accept_count += 1
        elif result.gate_decision.verdict == "REJECT":
            self.state.reject_count += 1
        else:
            self.state.explore_count += 1

        result.elapsed_seconds = time.time() - start

        artifact_results = {
            "round_num": result.round_num,
            "hypothesis": result.details.get("hypothesis", {}),
            "config": result.details.get("artifact_config", {}),
            "phase_scores": result.details.get("phase_scores", {}),
            "phase_analyses": result.details.get("phase_analyses", {}),
            "telescope_summary": result.details.get("telescope_summary", {}),
            "deep_analysis": result.details.get("deep_analysis", {}),
            "sota_scan": result.details.get("sota_scan", {}),
            "failure_distribution": result.failure_distribution,
            "phase_details": {
                "smoke": result.details.get("smoke", {}),
                "poc": result.details.get("poc", {}),
                "full": result.details.get("full", {}),
            },
            "smoke_score": result.smoke_score,
            "poc_score": result.poc_score,
            "full_score": result.full_score,
            "elapsed_seconds": result.elapsed_seconds,
            "cost_usd": result.cost_usd,
            "llm_usage": result.llm_usage,
            "budget_exceeded": result.details.get("budget_exceeded", False),
            "gate_decision": {
                "verdict": result.gate_decision.verdict if result.gate_decision else None,
                "confidence": result.gate_decision.confidence if result.gate_decision else None,
                "reason": result.gate_decision.reason if result.gate_decision else None,
                "details": result.gate_decision.details if result.gate_decision else {},
            },
        }
        artifact_analysis = {
            "phase_analyses": result.details.get("phase_analyses", {}),
            "telescope_summary": result.details.get("telescope_summary", {}),
            "deep_analysis": result.details.get("deep_analysis", {}),
            "sota_scan": result.details.get("sota_scan", {}),
        }
        finalize_experiment_dir(
            result.details.get("experiment_dir", self.project_dir),
            artifact_results,
            artifact_analysis,
            result.details.get("log_path"),
            result.details.get("script_path"),
        )

        self._record_round(result)
        return result

    def should_stop(self) -> tuple[bool, str]:
        """Check if the experiment should stop."""
        if self.max_cost_usd is not None and self.state.total_cost_usd >= self.max_cost_usd:
            return True, f"Budget reached: spent ${self.state.total_cost_usd:.4f} of ${self.max_cost_usd:.4f}"
        return check_stop_condition(
            current_round=len(self.state.rounds),
            max_rounds=self.max_rounds,
            gate_decisions=self.state.gate_decisions(),
            current_score=self.state.current_score,
            target_threshold=self.target_threshold,
            baseline_score=self.state.baseline_score,
        )

    def _analyze_phase(
        self,
        *,
        phase: str,
        hypothesis: dict[str, Any],
        score: float | None,
        details: dict[str, Any],
        smoke_analysis: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        summary = self._compact_eval_summary(score, details)
        base_delta = (score or 0.0) - self.state.baseline_score

        if phase == "smoke":
            prompt = f"""
Analyze the smoke autoresearch phase.

Hypothesis:
{json.dumps(hypothesis, indent=2)}

Baseline score: {self.state.baseline_score}
Smoke summary:
{json.dumps(summary, indent=2)}

Respond with JSON:
{{
  "has_signal": true,
  "signal_categories": ["..."],
  "weak_categories": ["..."],
  "dead_categories": ["..."],
  "smoke_delta": {base_delta},
  "recommendation": "poc|skip_to_analysis|abort"
}}
""".strip()
            fallback = {
                "has_signal": base_delta > 0,
                "signal_categories": [],
                "weak_categories": list(summary["error_breakdown"].keys())[:3],
                "dead_categories": [],
                "smoke_delta": base_delta,
                "recommendation": "poc" if base_delta > 0 else "skip_to_analysis",
            }
        else:
            prompt = f"""
Analyze the poc autoresearch phase.

Hypothesis:
{json.dumps(hypothesis, indent=2)}

Smoke analysis:
{json.dumps(smoke_analysis or {}, indent=2)}

POC summary:
{json.dumps(summary, indent=2)}

Respond with JSON:
{{
  "weak_spots_resolved": true,
  "new_regressions": [],
  "viable_for_scale": true,
  "poc_delta": {base_delta},
  "recommendation": "scale|iterate_poc|abort"
}}
""".strip()
            fallback = {
                "weak_spots_resolved": base_delta >= 0,
                "new_regressions": [],
                "viable_for_scale": base_delta >= -self.regression_reject_threshold,
                "poc_delta": base_delta,
                "recommendation": "scale" if base_delta >= 0 else "iterate_poc",
            }
        try:
            parsed, metadata = call_json(
                prompt,
                llm_url=self.llm_url,
                llm_model=self.llm_model,
                think=self.think,
                pricing=self.pricing,
            )
            return self._merge_defaults(parsed, fallback), metadata["usage"]
        except Exception:
            return fallback, self._empty_usage()

    def _summarize_telescope(
        self,
        result: RoundResult,
        *,
        stopped_at: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        phase_scores = result.details.get("phase_scores", {})
        phase_analyses = result.details.get("phase_analyses", {})
        final_score = (
            result.full_score
            if result.full_score is not None
            else result.poc_score
            if result.poc_score is not None
            else result.smoke_score
        )
        completed_phases = [phase for phase in ("smoke", "poc", "full") if phase_scores.get(phase) is not None]
        prompt = f"""
Summarize the telescope evaluation for this round.

Baseline score: {self.state.baseline_score}
Phase scores:
{json.dumps(phase_scores, indent=2)}

Phase analyses:
{json.dumps(phase_analyses, indent=2)}

Failure distribution:
{json.dumps(result.failure_distribution, indent=2)}

Respond with JSON:
{{
  "final_score": {final_score},
  "phases_completed": {json.dumps(completed_phases)},
  "stopped_at": "{stopped_at or ''}",
  "primary_delta": {(final_score or 0.0) - self.state.baseline_score},
  "metric_improved": true,
  "signal_strength": "strong|moderate|weak|noise",
  "per_category": {{}},
  "sample_sizes": {json.dumps(self._canonical_phase_sample_sizes(result))}
}}
""".strip()
        fallback = {
            "final_score": final_score,
            "phases_completed": completed_phases,
            "stopped_at": stopped_at,
            "primary_delta": (final_score or 0.0) - self.state.baseline_score,
            "metric_improved": (final_score or 0.0) > self.state.baseline_score,
            "signal_strength": self._heuristic_signal_strength(final_score or 0.0, result.smoke_score, result.poc_score),
            "per_category": result.failure_distribution,
            "sample_sizes": self._canonical_phase_sample_sizes(result),
        }
        try:
            parsed, metadata = call_json(
                prompt,
                llm_url=self.llm_url,
                llm_model=self.llm_model,
                think=self.think,
                pricing=self.pricing,
            )
            merged = self._merge_defaults(parsed, fallback)
            for key in ("final_score", "phases_completed", "stopped_at", "primary_delta", "metric_improved", "per_category", "sample_sizes"):
                merged[key] = fallback[key]
            return merged, metadata["usage"]
        except Exception:
            return fallback, self._empty_usage()

    def _deep_analysis(
        self,
        result: RoundResult,
        hypothesis: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        telescope_summary = result.details.get("telescope_summary", {})
        prompt = f"""
Perform the mandatory 5-question deep analysis for this autoresearch round.

Hypothesis:
{json.dumps(hypothesis, indent=2)}

Phase scores:
{json.dumps(result.details.get("phase_scores", {}), indent=2)}

Failure distribution:
{json.dumps(result.failure_distribution, indent=2)}

Telescope summary:
{json.dumps(telescope_summary, indent=2)}

Answer all five questions in JSON:
{{
  "question_1_metric_movement": "<What moved and how reliable is that movement?>",
  "question_2_failure_modes": "<Which failure modes dominate and what do they imply?>",
  "question_3_hypothesis_support": "<Did the evidence support the hypothesis theory?>",
  "question_4_regression_and_risk": "<What regressions or risks remain?>",
  "question_5_next_action": "<What should the next round do?>",
  "signal_strength": "strong|moderate|weak|noise",
  "recommended_next_move": "accept|reject|explore",
  "evidence_summary": "<short synthesis>"
}}
""".strip()
        fallback = {
            "question_1_metric_movement": f"Primary delta was {telescope_summary.get('primary_delta', 0.0):+.4f}.",
            "question_2_failure_modes": f"Top failures: {self._top_failure_text(result.failure_distribution)}.",
            "question_3_hypothesis_support": "Partial support." if (result.full_score or 0.0) >= self.state.baseline_score else "Weak support.",
            "question_4_regression_and_risk": "Regression risk remains in the dominant failure categories.",
            "question_5_next_action": "Refine prompt and tool-use guidance before scaling further.",
            "signal_strength": telescope_summary.get(
                "signal_strength",
                self._heuristic_signal_strength(result.full_score or 0.0, result.smoke_score, result.poc_score),
            ),
            "recommended_next_move": "accept"
            if (result.full_score or result.poc_score or result.smoke_score or 0.0) - self.state.baseline_score >= self.target_threshold
            else "explore",
            "evidence_summary": "Fallback heuristic analysis generated because the LLM deep-analysis step failed.",
        }
        try:
            parsed, metadata = call_json(
                prompt,
                llm_url=self.llm_url,
                llm_model=self.llm_model,
                think=self.think,
                pricing=self.pricing,
            )
            return self._merge_defaults(parsed, fallback), metadata["usage"]
        except Exception:
            return fallback, self._empty_usage()

    def _sota_scan(
        self,
        result: RoundResult,
        hypothesis: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        prompt = f"""
SOTA scan for SOPBench competitiveness.

Hypothesis:
{json.dumps(hypothesis, indent=2)}

Round outcome:
{json.dumps({
    "phase_scores": result.details.get("phase_scores", {}),
    "gate_decision": result.gate_decision.verdict if result.gate_decision else None,
    "failure_distribution": result.failure_distribution,
    "deep_notes": result.details.get("deep_analysis", {}),
}, indent=2)}

Respond with JSON:
{{
  "competitive_now": true,
  "gap_summary": "<what still separates this from stronger systems?>",
  "promising_external_adaptations": ["..."],
  "adapt_now": true,
  "scan_summary": "<brief synthesis>"
}}
""".strip()
        fallback = {
            "competitive_now": False,
            "gap_summary": "The current prompt-only approach still shows avoidable failure concentration.",
            "promising_external_adaptations": [],
            "adapt_now": False,
            "scan_summary": "Fallback SOTA scan: no external adaptation recommendations available.",
        }
        try:
            parsed, metadata = call_json(
                prompt,
                llm_url=self.llm_url,
                llm_model=self.llm_model,
                think=self.think,
                pricing=self.pricing,
            )
            merged = self._merge_defaults(parsed, fallback)
            if not isinstance(merged.get("promising_external_adaptations"), list):
                merged["promising_external_adaptations"] = []
            return merged, metadata["usage"]
        except Exception:
            return fallback, self._empty_usage()

    def _compact_eval_summary(self, score: float | None, details: dict[str, Any]) -> dict[str, Any]:
        failures = []
        for failure in details.get("failures", [])[:5]:
            failures.append(
                {
                    "task_label": failure.get("task_label"),
                    "failure_reason": failure.get("failure_reason"),
                    "error_type": failure.get("error_type"),
                }
            )
        return {
            "score": score,
            "total_tasks": details.get("total_tasks"),
            "passed": details.get("passed"),
            "failed": details.get("failed"),
            "completion_rate": details.get("completion_rate"),
            "error_breakdown": details.get("error_breakdown", {}),
            "failure_category_counts": (details.get("failure_classification") or {}).get("category_counts", {}),
            "sample_failures": failures,
        }

    def _extract_failure_distribution(self, details: dict[str, Any]) -> dict[str, int]:
        if "failure_classification" in details:
            return details["failure_classification"].get("category_counts", {})
        if "task_results" in details:
            classify_input = [
                (task_result.get("label", ""), task_result.get("_task_data", {}), task_result.get("_tool_calls", []))
                for task_result in details["task_results"]
            ]
            return classify_batch(classify_input).get("category_counts", {})
        return dict(details.get("error_breakdown", {}))

    def _canonical_phase_sample_sizes(self, result: RoundResult) -> dict[str, int | None]:
        sizes: dict[str, int | None] = {}
        for phase in ("smoke", "poc", "full"):
            details = result.details.get(phase, {}) or {}
            total_tasks = details.get("total_tasks")
            if total_tasks is None:
                task_results = details.get("task_results") or []
                if task_results:
                    total_tasks = len(task_results)
                else:
                    total_tasks = self.phase_sizes.get(phase)
            sizes[phase] = total_tasks
        return sizes

    def _heuristic_signal_strength(
        self,
        full_score: float,
        smoke_score: float | None,
        poc_score: float | None,
    ) -> str:
        scores = [score for score in [smoke_score, poc_score, full_score] if score is not None]
        if not scores:
            return "noise"
        delta = full_score - self.state.baseline_score
        variance = max(scores) - min(scores) if len(scores) > 1 else 0.0
        if delta >= self.target_threshold:
            return "strong"
        if delta > 0 and variance < 0.05:
            return "moderate"
        if delta > 0:
            return "weak"
        return "noise"

    def _merge_defaults(self, parsed: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
        merged = dict(fallback)
        for key, value in parsed.items():
            if value not in (None, ""):
                merged[key] = value
        return merged

    def _budget_gate(self, result: RoundResult, *, phase: str) -> None:
        if self.max_cost_usd is None:
            return
        if self.state.total_cost_usd + result.cost_usd > self.max_cost_usd:
            result.details["budget_exceeded"] = True
            result.details["budget_phase"] = phase

    def _budget_reject(self, result: RoundResult) -> GateDecision:
        return GateDecision(
            verdict="REJECT",
            confidence="high",
            reason=(
                f"Budget exceeded at {result.details.get('budget_phase', 'unknown phase')}: "
                f"${self.state.total_cost_usd + result.cost_usd:.4f} > ${self.max_cost_usd:.4f}"
            ),
            details={
                "budget_exceeded": True,
                "budget_phase": result.details.get("budget_phase"),
                "cost_usd": result.cost_usd,
                "max_cost_usd": self.max_cost_usd,
            },
        )

    def _record_round(self, result: RoundResult) -> None:
        self.state.rounds.append(result)
        self.state.total_cost_usd += result.cost_usd

        # Compact per-task results for ledger (no conversation histories)
        task_results_compact = []
        for phase in ("smoke", "poc", "full"):
            phase_details = result.details.get(phase, {})
            for tr in phase_details.get("task_results", []):
                task_results_compact.append({
                    "label": tr.get("label"),
                    "passed": tr.get("passed", False),
                    "failure_reason": tr.get("failure_reason"),
                    "completed": tr.get("completed", False),
                    "steps_taken": tr.get("steps_taken", 0),
                    "tool_calls": len(tr.get("_tool_calls", [])),
                })

        entry = {
            "round": result.round_num,
            "timestamp": time.time(),
            "smoke_score": result.smoke_score,
            "poc_score": result.poc_score,
            "full_score": result.full_score,
            # backward compat aliases
            "coarse_score": result.smoke_score,
            "fine_score": result.poc_score,
            "verdict": result.gate_decision.verdict if result.gate_decision else "N/A",
            "confidence": result.gate_decision.confidence if result.gate_decision else "N/A",
            "reason": result.gate_decision.reason if result.gate_decision else "",
            "elapsed_seconds": result.elapsed_seconds,
            "failure_distribution": result.failure_distribution,
            "task_results": task_results_compact,
            "cost_usd": result.cost_usd,
            "llm_usage": result.llm_usage,
            "hypothesis": result.details.get("hypothesis", {}),
            "phase_scores": result.details.get("phase_scores", {}),
            "phase_analyses": result.details.get("phase_analyses", {}),
            "telescope_summary": result.details.get("telescope_summary", {}),
            "deep_analysis": result.details.get("deep_analysis", {}),
            "sota_scan": result.details.get("sota_scan", {}),
            "budget_exceeded": result.details.get("budget_exceeded", False),
        }
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a") as handle:
            handle.write(json.dumps(entry) + "\n")

    def _empty_usage(self) -> dict[str, Any]:
        return {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0.0,
        }

    def _add_usage(self, result: RoundResult, usage: dict[str, Any] | None) -> None:
        if not usage:
            return
        for key in ("calls", "prompt_tokens", "completion_tokens", "total_tokens"):
            result.llm_usage[key] = result.llm_usage.get(key, 0) + int(usage.get(key, 0))
        result.llm_usage["cost_usd"] = result.llm_usage.get("cost_usd", 0.0) + float(usage.get("cost_usd", 0.0))
        result.cost_usd += float(usage.get("cost_usd", 0.0))

    def _top_failure_text(self, counts: dict[str, int]) -> str:
        if not counts:
            return "none"
        top = sorted(counts.items(), key=lambda item: item[1], reverse=True)[:3]
        return ", ".join(f"{name}={count}" for name, count in top)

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
            "total_cost_usd": self.state.total_cost_usd,
        }

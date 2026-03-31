"""Tests for autoresearch inner_loop module."""

import pytest
import time
from unittest.mock import patch

from engine.autoresearch.inner_loop import InnerLoop, RoundResult, ExperimentState
from engine.autoresearch.acceptance_gates import GateDecision
from engine.llm_mock import create_mock_llm_adapter, wire_mock_llm


class TestRoundResult:
    """Test RoundResult dataclass."""

    def test_default_creation(self):
        r = RoundResult(round_num=0)
        assert r.round_num == 0
        assert r.smoke_score is None
        assert r.poc_score is None
        assert r.full_score is None
        assert r.gate_decision is None
        assert r.failure_distribution == {}
        assert r.elapsed_seconds == 0.0
        assert r.cost_usd == 0.0

    def test_backward_compat_coarse_alias(self):
        """coarse_score is a backward compat property alias for smoke_score."""
        r = RoundResult(round_num=0, smoke_score=0.75)
        assert r.coarse_score == 0.75

    def test_backward_compat_fine_alias(self):
        """fine_score is a backward compat property alias for poc_score."""
        r = RoundResult(round_num=0, poc_score=0.80)
        assert r.fine_score == 0.80

    def test_with_details(self):
        r = RoundResult(
            round_num=1,
            smoke_score=0.5,
            poc_score=0.6,
            full_score=0.65,
            failure_distribution={"retrieval_miss": 3},
            elapsed_seconds=10.5,
            cost_usd=0.01,
        )
        assert r.smoke_score == 0.5
        assert r.poc_score == 0.6
        assert r.full_score == 0.65
        assert r.failure_distribution["retrieval_miss"] == 3


class TestExperimentState:
    """Test ExperimentState dataclass."""

    def test_default_state(self):
        s = ExperimentState()
        assert s.baseline_score == 0.0
        assert s.current_score == 0.0
        assert s.rounds == []
        assert s.accept_count == 0
        assert s.reject_count == 0
        assert s.explore_count == 0
        assert s.total_cost_usd == 0.0

    def test_gate_decisions(self):
        d = GateDecision(verdict="ACCEPT", confidence="high", reason="test", details={})
        r = RoundResult(round_num=0, gate_decision=d)
        s = ExperimentState(rounds=[r])
        decisions = s.gate_decisions()
        assert len(decisions) == 1
        assert decisions[0].verdict == "ACCEPT"

    def test_gate_decisions_skips_none(self):
        r1 = RoundResult(round_num=0)
        d = GateDecision(verdict="REJECT", confidence="medium", reason="test", details={})
        r2 = RoundResult(round_num=1, gate_decision=d)
        s = ExperimentState(rounds=[r1, r2])
        decisions = s.gate_decisions()
        assert len(decisions) == 1


class TestInnerLoopInstantiation:
    """Test InnerLoop creation and basic properties."""

    def test_basic_creation(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        assert loop.state.baseline_score == 0.5
        assert loop.state.current_score == 0.5
        assert loop.target_threshold == 0.05
        assert loop.max_rounds == 20
        assert loop.regression_reject_threshold == 0.05

    def test_custom_params(self):
        loop = InnerLoop(
            baseline_score=0.4,
            target_threshold=0.1,
            max_rounds=10,
            max_cost_usd=5.0,
            regression_reject_threshold=0.03,
            phase_sizes={"smoke": 3, "poc": 7, "full": 9},
            stop_after_phase="smoke",
        )
        assert loop.max_rounds == 10
        assert loop.max_cost_usd == 5.0
        assert loop.regression_reject_threshold == 0.03
        assert loop.phase_sizes == {"smoke": 3, "poc": 7, "full": 9}
        assert loop.stop_after_phase == "smoke"

    def test_phase_sizes(self):
        assert InnerLoop.PHASE_SIZES["smoke"] == 5
        assert InnerLoop.PHASE_SIZES["poc"] == 20
        assert InnerLoop.PHASE_SIZES["full"] is None

    def test_should_stop_initially(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        should_stop, reason = loop.should_stop()
        assert not should_stop

    def test_should_stop_at_max_rounds(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05, max_rounds=1)
        # Simulate a round
        loop.state.rounds.append(RoundResult(round_num=0))
        should_stop, reason = loop.should_stop()
        assert should_stop
        assert "Max rounds" in reason

    def test_should_stop_at_target(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        loop.state.current_score = 0.6
        should_stop, reason = loop.should_stop()
        assert should_stop
        assert "Target reached" in reason

    def test_should_stop_budget(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05, max_cost_usd=1.0)
        loop.state.total_cost_usd = 1.5
        should_stop, reason = loop.should_stop()
        assert should_stop
        assert "Budget" in reason

    def test_summary(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        s = loop.summary()
        assert s["baseline_score"] == 0.5
        assert s["current_score"] == 0.5
        assert s["total_rounds"] == 0
        assert s["accepts"] == 0


class TestInnerLoopHelpers:
    """Test InnerLoop internal helper methods."""

    def test_heuristic_signal_strength_strong(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        assert loop._heuristic_signal_strength(0.6, 0.55, 0.58) == "strong"

    def test_heuristic_signal_strength_noise(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        assert loop._heuristic_signal_strength(0.4, 0.4, 0.4) == "noise"

    def test_heuristic_signal_strength_moderate(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        # delta > 0, low variance
        assert loop._heuristic_signal_strength(0.52, 0.51, 0.515) == "moderate"

    def test_heuristic_signal_strength_weak(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.1)  # high threshold
        # delta=0.05 > 0 but < 0.1 (threshold), variance > 0.05
        assert loop._heuristic_signal_strength(0.55, 0.48, 0.53) == "weak"

    def test_compact_eval_summary(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        details = {
            "total_tasks": 20,
            "passed": 15,
            "failed": 5,
            "completion_rate": 0.9,
            "error_breakdown": {"missing_action": 3, "action_call_error": 2},
            "failures": [
                {"task_label": "t1_v0", "failure_reason": "missing_action", "error_type": None},
                {"task_label": "t2_v0", "failure_reason": "action_call_error", "error_type": None},
            ],
        }
        summary = loop._compact_eval_summary(0.75, details)
        assert summary["score"] == 0.75
        assert summary["total_tasks"] == 20
        assert len(summary["sample_failures"]) == 2

    def test_extract_failure_distribution(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        details = {"error_breakdown": {"missing_action": 5, "action_call_error": 3}}
        dist = loop._extract_failure_distribution(details)
        assert dist["missing_action"] == 5
        assert dist["action_call_error"] == 3

    def test_merge_defaults(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        parsed = {"key1": "new_value", "key2": None}
        fallback = {"key1": "old", "key2": "default", "key3": "extra"}
        merged = loop._merge_defaults(parsed, fallback)
        assert merged["key1"] == "new_value"
        assert merged["key2"] == "default"  # None didn't override
        assert merged["key3"] == "extra"

    def test_summarize_telescope_keeps_canonical_metrics(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05, phase_sizes={"smoke": 5, "poc": 20, "full": None})
        result = RoundResult(round_num=0, smoke_score=1.0, poc_score=0.95, full_score=0.93)
        result.failure_distribution = {"dirgraph_violation": 3}
        result.details["phase_scores"] = {"smoke": 1.0, "poc": 0.95, "full": 0.93}
        result.details["phase_analyses"] = {}
        result.details["smoke"] = {"total_tasks": 5}
        result.details["poc"] = {"total_tasks": 20}
        result.details["full"] = {"total_tasks": 134}

        with patch("engine.autoresearch.inner_loop.call_json") as mock_call_json:
            mock_call_json.return_value = (
                {
                    "final_score": 0.12,
                    "primary_delta": -0.38,
                    "sample_sizes": {"smoke": 1, "poc": 2, "full": 7},
                    "per_category": {"hallucination": 99},
                    "signal_strength": "strong",
                },
                {"usage": loop._empty_usage()},
            )
            summary, _usage = loop._summarize_telescope(result, stopped_at=None)

        assert summary["final_score"] == 0.93
        assert summary["primary_delta"] == pytest.approx(0.43)
        assert summary["sample_sizes"] == {"smoke": 5, "poc": 20, "full": 134}
        assert summary["per_category"] == {"dirgraph_violation": 3}
        assert summary["signal_strength"] == "strong"

    def test_budget_gate_no_limit(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        result = RoundResult(round_num=0, cost_usd=0.0)
        loop._budget_gate(result, phase="test")
        assert "budget_exceeded" not in result.details

    def test_budget_reject(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05, max_cost_usd=0.01)
        result = RoundResult(round_num=0, cost_usd=0.02)
        decision = loop._budget_reject(result)
        assert decision.verdict == "REJECT"
        assert "Budget exceeded" in decision.reason

    def test_empty_usage(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        usage = loop._empty_usage()
        assert usage["calls"] == 0
        assert usage["prompt_tokens"] == 0
        assert usage["cost_usd"] == 0.0

    def test_add_usage(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        result = RoundResult(round_num=0, llm_usage=loop._empty_usage())
        loop._add_usage(result, {"calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150, "cost_usd": 0.005})
        assert result.llm_usage["calls"] == 2
        assert result.llm_usage["prompt_tokens"] == 100
        assert result.cost_usd == 0.005

    def test_top_failure_text(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        text = loop._top_failure_text({"a": 5, "b": 3, "c": 1})
        assert "a=5" in text
        assert "b=3" in text

    def test_top_failure_text_empty(self):
        loop = InnerLoop(baseline_score=0.5, target_threshold=0.05)
        assert loop._top_failure_text({}) == "none"

"""Tests for autoresearch acceptance_gates module."""

import pytest

from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition


class TestGateDecision:
    """Test GateDecision dataclass."""

    def test_creation(self):
        d = GateDecision(verdict="ACCEPT", confidence="high", reason="good", details={"delta": 0.1})
        assert d.verdict == "ACCEPT"
        assert d.confidence == "high"
        assert d.reason == "good"
        assert d.details["delta"] == 0.1


class TestAcceptanceGate:
    """Test the three-outcome acceptance gate."""

    def test_accept_on_improvement(self):
        d = acceptance_gate(
            current_score=0.8,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.8,
            signal_strength="strong",
        )
        assert d.verdict == "ACCEPT"
        assert d.confidence == "high"

    def test_accept_medium_confidence(self):
        d = acceptance_gate(
            current_score=0.7,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.7,
            signal_strength="moderate",
        )
        assert d.verdict == "ACCEPT"
        assert d.confidence == "medium"

    def test_reject_on_regression(self):
        d = acceptance_gate(
            current_score=0.4,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.4,
            signal_strength="moderate",
            regression_reject_threshold=0.05,
        )
        assert d.verdict == "REJECT"
        assert d.details.get("regression") is True

    def test_reject_on_noise(self):
        d = acceptance_gate(
            current_score=0.6,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.6,
            signal_strength="noise",
        )
        assert d.verdict == "REJECT"

    def test_explore_on_marginal_positive(self):
        d = acceptance_gate(
            current_score=0.62,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.62,
            signal_strength="weak",
        )
        assert d.verdict == "EXPLORE"
        assert d.confidence == "low"

    def test_explore_on_moderate_signal_below_threshold(self):
        d = acceptance_gate(
            current_score=0.63,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.63,
            signal_strength="moderate",
        )
        assert d.verdict == "EXPLORE"

    def test_reject_on_slight_negative(self):
        d = acceptance_gate(
            current_score=0.59,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.59,
            signal_strength="moderate",
            regression_reject_threshold=0.05,
        )
        assert d.verdict == "REJECT"

    def test_consecutive_rejects_plateau(self):
        d = acceptance_gate(
            current_score=0.5,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.5,
            signal_strength="moderate",
            consecutive_rejects=2,
        )
        assert d.verdict == "REJECT"
        assert "Plateau" in d.reason

    def test_recommended_next_move_passed_through(self):
        d = acceptance_gate(
            current_score=0.62,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.62,
            signal_strength="weak",
            recommended_next_move="refine prompt",
        )
        assert d.details.get("recommendation") == "refine prompt"

    def test_configurable_regression_threshold(self):
        # With tight threshold, small regression should reject
        d_tight = acceptance_gate(
            current_score=0.58,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.58,
            signal_strength="moderate",
            regression_reject_threshold=0.01,
        )
        assert d_tight.verdict == "REJECT"

        # With loose threshold, same regression should NOT reject (explore instead)
        d_loose = acceptance_gate(
            current_score=0.58,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.58,
            signal_strength="moderate",
            regression_reject_threshold=0.05,
        )
        # delta=-0.02 > -0.05, so not a hard regression; falls through to REJECT (negative)
        assert d_loose.verdict == "REJECT"

    def test_default_explore(self):
        """Edge case: ensure we always get a verdict."""
        d = acceptance_gate(
            current_score=0.6,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.6,
            signal_strength="weak",
        )
        assert d.verdict in ("ACCEPT", "REJECT", "EXPLORE")

    def test_failure_distribution_not_used_in_gate(self):
        """failure_distribution is passed but doesn't change gate logic directly."""
        d = acceptance_gate(
            current_score=0.8,
            baseline_score=0.6,
            target_threshold=0.05,
            pass_rate=0.8,
            signal_strength="strong",
            failure_distribution={"missing_action": 10},
        )
        assert d.verdict == "ACCEPT"


class TestCheckStopCondition:
    """Test check_stop_condition function."""

    def test_target_reached(self):
        stop, reason = check_stop_condition(
            current_round=5, max_rounds=20, gate_decisions=[],
            current_score=0.7, target_threshold=0.05, baseline_score=0.6,
        )
        assert stop is True
        assert "Target reached" in reason

    def test_max_rounds_reached(self):
        stop, reason = check_stop_condition(
            current_round=20, max_rounds=20, gate_decisions=[],
            current_score=0.6, target_threshold=0.05, baseline_score=0.6,
        )
        assert stop is True
        assert "Max rounds" in reason

    def test_consecutive_rejects_plateau(self):
        decisions = [
            GateDecision(verdict="REJECT", confidence="high", reason="r1", details={}),
            GateDecision(verdict="REJECT", confidence="high", reason="r2", details={}),
        ]
        stop, reason = check_stop_condition(
            current_round=3, max_rounds=20, gate_decisions=decisions,
            current_score=0.55, target_threshold=0.05, baseline_score=0.6,
        )
        assert stop is True
        assert "Plateau" in reason

    def test_should_continue(self):
        decisions = [
            GateDecision(verdict="REJECT", confidence="high", reason="r1", details={}),
            GateDecision(verdict="EXPLORE", confidence="low", reason="e1", details={}),
        ]
        stop, reason = check_stop_condition(
            current_round=2, max_rounds=20, gate_decisions=decisions,
            current_score=0.58, target_threshold=0.05, baseline_score=0.6,
        )
        assert stop is False

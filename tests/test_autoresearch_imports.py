"""Smoke tests for autoresearch module imports."""

import pytest


class TestAutoresearchInitExports:
    """Test that __init__.py exports the expected symbols."""

    def test_inner_loop_exports(self):
        from engine.autoresearch import InnerLoop, RoundResult, ExperimentState
        assert InnerLoop is not None
        assert RoundResult is not None
        assert ExperimentState is not None

    def test_acceptance_gate_exports(self):
        from engine.autoresearch import GateDecision, acceptance_gate, check_stop_condition
        assert GateDecision is not None
        assert callable(acceptance_gate)
        assert callable(check_stop_condition)

    def test_failure_classifier_exports(self):
        from engine.autoresearch import classify_failure, classify_batch, FAILURE_CATEGORIES
        assert callable(classify_failure)
        assert callable(classify_batch)
        assert isinstance(FAILURE_CATEGORIES, dict)
        assert "success" in FAILURE_CATEGORIES

    def test_evaluate_fn_exports(self):
        from engine.autoresearch import EvaluateFn, make_evaluate_fn
        assert EvaluateFn is not None
        assert callable(make_evaluate_fn)

    def test_hypothesis_selector_export(self):
        from engine.autoresearch import select_hypothesis
        assert callable(select_hypothesis)

    def test_llm_utils_export(self):
        from engine.autoresearch import LLMPricing
        assert LLMPricing is not None


class TestDirectImports:
    """Test importing directly from submodules."""

    def test_inner_loop_module(self):
        from engine.autoresearch.inner_loop import InnerLoop, RoundResult, ExperimentState
        assert hasattr(InnerLoop, "run_round")
        assert hasattr(InnerLoop, "should_stop")
        assert hasattr(InnerLoop, "PHASE_SIZES")
        assert isinstance(InnerLoop.PHASE_SIZES, dict)
        assert "smoke" in InnerLoop.PHASE_SIZES

    def test_acceptance_gates_module(self):
        from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition
        d = GateDecision(verdict="ACCEPT", confidence="high", reason="test", details={})
        assert d.verdict == "ACCEPT"

    def test_failure_classifier_module(self):
        from engine.autoresearch.failure_classifier import classify_failure, classify_batch, FAILURE_CATEGORIES
        assert len(FAILURE_CATEGORIES) >= 6

    def test_evaluate_fn_module(self):
        from engine.autoresearch.evaluate_fn import (
            EvaluateFn, make_evaluate_fn, SUBSET_SIZES, MODE_ALIASES, _select_subset, _evaluate_outcome
        )
        assert "smoke" in SUBSET_SIZES
        assert "poc" in SUBSET_SIZES
        assert SUBSET_SIZES["smoke"] == 5
        assert SUBSET_SIZES["poc"] == 20
        assert MODE_ALIASES["smoke"] == "smoke"
        assert MODE_ALIASES["poc"] == "poc"
        # Legacy aliases map to canonical names
        assert MODE_ALIASES["coarse"] == "smoke"
        assert MODE_ALIASES["fine"] == "poc"

    def test_hypothesis_selector_module(self):
        from engine.autoresearch.hypothesis_selector import select_hypothesis, _catalog, _default_hypothesis
        catalog = _catalog()
        assert isinstance(catalog, list)
        assert len(catalog) > 0

    def test_llm_utils_module(self):
        from engine.autoresearch.llm_utils import (
            LLMPricing, LLMUsage, parse_json_object, snapshot_usage, usage_delta, call_json
        )
        assert callable(parse_json_object)
        assert callable(snapshot_usage)
        assert callable(usage_delta)

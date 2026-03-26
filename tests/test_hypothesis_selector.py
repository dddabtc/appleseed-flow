"""Tests for autoresearch hypothesis_selector module."""

import pytest
from unittest.mock import patch, MagicMock

from engine.autoresearch.hypothesis_selector import (
    select_hypothesis,
    _catalog,
    _catalog_by_name,
    _default_hypothesis,
    _top_failures,
    _summarize_round,
    _merge_modifications,
    _normalize_hypothesis,
)
from engine.autoresearch.inner_loop import ExperimentState, RoundResult
from engine.autoresearch.acceptance_gates import GateDecision
from engine.llm_mock import create_mock_llm_adapter, wire_mock_llm


class TestSeedCatalog:
    """Test the seed hypothesis catalog."""

    def test_catalog_is_list(self):
        catalog = _catalog()
        assert isinstance(catalog, list)
        assert len(catalog) >= 10

    def test_catalog_entries_have_required_keys(self):
        for item in _catalog():
            assert "name" in item
            assert "description" in item
            assert "modifications" in item

    def test_catalog_by_name(self):
        by_name = _catalog_by_name()
        assert "dag_strict_sequencing" in by_name
        assert "constraint_parameter_injection" in by_name

    def test_default_hypothesis_cycling(self):
        h0 = _default_hypothesis(0)
        h1 = _default_hypothesis(1)
        # Should cycle through different seeds
        assert h0["name"].startswith("round_0_")
        assert h1["name"].startswith("round_1_")


class TestHelperFunctions:
    """Test helper functions."""

    def test_top_failures(self):
        counts = {"a": 5, "b": 3, "c": 1, "d": 8}
        top = _top_failures(counts, limit=3)
        assert len(top) == 3
        assert top[0]["category"] == "d"
        assert top[0]["count"] == 8

    def test_merge_modifications(self):
        base = {"agent_loop": {"prompt_suffix": "old", "max_steps": 10}}
        override = {"agent_loop": {"prompt_suffix": "new"}}
        merged = _merge_modifications(base, override)
        assert merged["agent_loop"]["prompt_suffix"] == "new"
        assert merged["agent_loop"]["max_steps"] == 10

    def test_merge_modifications_no_override(self):
        base = {"agent_loop": {"prompt_suffix": "old"}}
        merged = _merge_modifications(base, None)
        assert merged == base

    def test_summarize_round(self):
        gate = GateDecision(verdict="ACCEPT", confidence="high", reason="good", details={})
        r = RoundResult(
            round_num=0,
            smoke_score=0.7,
            gate_decision=gate,
            failure_distribution={"missing_action": 2},
        )
        r.details = {
            "deep_analysis": {"signal_strength": "strong"},
            "phase_scores": {"smoke": 0.7},
            "hypothesis": {"name": "test_hypo"},
        }
        summary = _summarize_round(r)
        assert summary["round"] == 0
        assert summary["verdict"] == "ACCEPT"
        assert summary["smoke_score"] == 0.7

    def test_normalize_hypothesis_basic(self):
        parsed = {
            "name": "my_test",
            "description": "A test hypothesis",
            "modifications": {"agent_loop": {"prompt_suffix": "test"}},
        }
        fallback = _default_hypothesis(0)
        h = _normalize_hypothesis(0, parsed, fallback)
        assert h["name"].startswith("round_0_")
        assert "my_test" in h["name"]
        assert h["selection_source"] == "llm"


class TestSelectHypothesisWithMock:
    """Test select_hypothesis using mock LLM."""

    @pytest.fixture(autouse=True)
    def setup_mock(self):
        wire_mock_llm()
        yield

    def test_returns_valid_hypothesis_dict(self):
        state = ExperimentState(baseline_score=0.5, current_score=0.5)
        h = select_hypothesis(round_num=0, experiment_state=state)
        assert isinstance(h, dict)
        assert "name" in h
        assert "description" in h
        assert "modifications" in h

    def test_has_required_keys(self):
        state = ExperimentState(baseline_score=0.5, current_score=0.5)
        h = select_hypothesis(round_num=0, experiment_state=state)
        assert "name" in h
        assert "description" in h
        assert "modifications" in h
        assert "rationale" in h or "seed_hypothesis_name" in h

    def test_with_prior_rounds(self):
        gate = GateDecision(verdict="REJECT", confidence="medium", reason="bad", details={})
        r = RoundResult(round_num=0, smoke_score=0.3, gate_decision=gate, failure_distribution={"missing_action": 5})
        r.details = {"phase_scores": {"smoke": 0.3}, "hypothesis": {"name": "old"}}
        state = ExperimentState(baseline_score=0.5, current_score=0.5, rounds=[r], reject_count=1)
        h = select_hypothesis(round_num=1, experiment_state=state)
        assert isinstance(h, dict)
        assert "name" in h

    def test_fallback_on_no_llm(self):
        """When LLM is not wired or fails, should still return a valid hypothesis."""
        from engine.steps.llm_call import set_llm_adapter
        set_llm_adapter(None)  # Unwire
        state = ExperimentState(baseline_score=0.5, current_score=0.5)
        # This should fall back to seed catalog
        h = select_hypothesis(round_num=0, experiment_state=state)
        assert isinstance(h, dict)
        assert "name" in h
        assert "description" in h
        # Rewire for other tests
        wire_mock_llm()

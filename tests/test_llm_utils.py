"""Tests for autoresearch llm_utils module."""

import pytest

from engine.autoresearch.llm_utils import (
    LLMPricing,
    LLMUsage,
    parse_json_object,
    snapshot_usage,
    usage_delta,
    call_json,
)
from engine.llm_mock import create_mock_llm_adapter, wire_mock_llm
from engine.steps.llm_call import set_llm_adapter


class TestLLMPricing:
    """Test LLMPricing dataclass."""

    def test_defaults(self):
        p = LLMPricing()
        assert p.input_per_m_tokens == 15.0
        assert p.output_per_m_tokens == 75.0

    def test_custom(self):
        p = LLMPricing(input_per_m_tokens=10.0, output_per_m_tokens=50.0)
        assert p.input_per_m_tokens == 10.0
        assert p.output_per_m_tokens == 50.0


class TestLLMUsage:
    """Test LLMUsage dataclass."""

    def test_defaults(self):
        u = LLMUsage()
        assert u.calls == 0
        assert u.prompt_tokens == 0
        assert u.completion_tokens == 0
        assert u.total_tokens == 0
        assert u.cost_usd == 0.0

    def test_to_dict(self):
        u = LLMUsage(calls=2, prompt_tokens=100, completion_tokens=50, total_tokens=150, cost_usd=0.01)
        d = u.to_dict()
        assert d["calls"] == 2
        assert d["prompt_tokens"] == 100
        assert d["cost_usd"] == 0.01


class TestParseJsonObject:
    """Test JSON parsing from LLM responses."""

    def test_plain_json(self):
        text = '{"key": "value", "num": 42}'
        result = parse_json_object(text)
        assert result == {"key": "value", "num": 42}

    def test_json_with_whitespace(self):
        text = '  {"key": "value"}  '
        result = parse_json_object(text)
        assert result == {"key": "value"}

    def test_json_in_code_fence(self):
        text = '```json\n{"key": "value"}\n```'
        result = parse_json_object(text)
        assert result == {"key": "value"}

    def test_json_in_code_fence_no_lang(self):
        text = '```\n{"key": "value"}\n```'
        result = parse_json_object(text)
        assert result == {"key": "value"}

    def test_json_embedded_in_text(self):
        text = 'Here is the result: {"key": "value"} end of message.'
        result = parse_json_object(text)
        assert result == {"key": "value"}

    def test_invalid_json_raises(self):
        with pytest.raises(ValueError, match="does not contain"):
            parse_json_object("no json here")

    def test_json_array_raises(self):
        with pytest.raises(ValueError, match="expected JSON object"):
            parse_json_object('[1, 2, 3]')

    def test_nested_json(self):
        text = '{"outer": {"inner": [1, 2, 3]}}'
        result = parse_json_object(text)
        assert result["outer"]["inner"] == [1, 2, 3]


class TestSnapshotUsage:
    """Test snapshot_usage function."""

    def test_none_adapter(self):
        result = snapshot_usage(None)
        assert result["calls"] == 0
        assert result["prompt_tokens"] == 0

    def test_adapter_with_snapshot(self):
        adapter = create_mock_llm_adapter()
        # Call it once
        adapter("hello")
        result = snapshot_usage(adapter)
        assert result["calls"] >= 1
        assert result["prompt_tokens"] > 0

    def test_adapter_without_snapshot(self):
        """Plain callable without snapshot_usage returns zeros."""

        def plain_adapter(prompt):
            return "response"

        result = snapshot_usage(plain_adapter)
        assert result["calls"] == 0


class TestUsageDelta:
    """Test usage_delta function."""

    def test_basic_delta(self):
        before = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        after = {"calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        usage = usage_delta(before, after)
        assert usage.calls == 2
        assert usage.prompt_tokens == 100
        assert usage.completion_tokens == 50
        assert usage.total_tokens == 150

    def test_cost_calculation(self):
        before = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        after = {"calls": 1, "prompt_tokens": 1000000, "completion_tokens": 1000000, "total_tokens": 2000000}
        pricing = LLMPricing(input_per_m_tokens=15.0, output_per_m_tokens=75.0)
        usage = usage_delta(before, after, pricing=pricing)
        expected_cost = (1000000 * 15.0 + 1000000 * 75.0) / 1_000_000
        assert abs(usage.cost_usd - expected_cost) < 0.001

    def test_no_negative_values(self):
        before = {"calls": 5, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        after = {"calls": 2, "prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70}
        usage = usage_delta(before, after)
        assert usage.calls == 0  # max(0, 2-5) = 0
        assert usage.prompt_tokens == 0

    def test_default_pricing(self):
        before = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        after = {"calls": 1, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        usage = usage_delta(before, after)  # No pricing specified
        assert usage.cost_usd > 0  # Should use defaults


class TestCallJsonWithMock:
    """Test call_json with mock LLM."""

    @pytest.fixture(autouse=True)
    def setup_mock(self):
        wire_mock_llm()
        yield
        set_llm_adapter(None)

    def test_parse_json_from_mock(self):
        # "select" keyword in prompt triggers mock
        result, metadata = call_json("select the best hypothesis for this round")
        assert isinstance(result, dict)
        assert "hypothesis_id" in result or "name" in result

    def test_metadata_has_usage(self):
        result, metadata = call_json("select the best hypothesis")
        assert "usage" in metadata
        assert "raw_response" in metadata

    def test_fallback_on_bad_json(self):
        """With a prompt that triggers default (non-JSON-like) response, should still work."""
        # The mock returns JSON for all responses, so this tests successful parsing
        result, metadata = call_json("analysis of the current round metrics")
        assert isinstance(result, dict)
        assert "metric_improved" in result

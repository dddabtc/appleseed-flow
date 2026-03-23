"""Tests for built-in hooks."""

import pytest

from engine.errors import DoomLoopError, FlowError
from engine.hooks.doom_loop import DoomLoopDetector
from engine.hooks.log_io import log_io_hook
from engine.hooks.validate_schema import validate_schema_hook


class TestValidateSchemaHook:
    def test_pass_when_no_schema(self):
        step = {"id": "s1", "type": "tool_call"}
        result = validate_schema_hook(step, {"anything": "goes"})
        assert result == {"anything": "goes"}

    def test_pass_valid_output(self):
        step = {
            "id": "s1",
            "output": {
                "name": {"type": "string"},
                "count": {"type": "integer"},
            },
        }
        output = {"name": "hello", "count": 5}
        assert validate_schema_hook(step, output) == output

    def test_fail_missing_key(self):
        step = {
            "id": "s1",
            "output": {"name": {"type": "string"}},
        }
        with pytest.raises(FlowError, match="Missing output key"):
            validate_schema_hook(step, {})

    def test_fail_wrong_type(self):
        step = {
            "id": "s1",
            "output": {"count": {"type": "integer"}},
        }
        with pytest.raises(FlowError, match="expected integer"):
            validate_schema_hook(step, {"count": "not_a_number"})

    def test_fail_enum_violation(self):
        step = {
            "id": "s1",
            "output": {
                "color": {"type": "string", "enum": ["red", "green", "blue"]},
            },
        }
        with pytest.raises(FlowError, match="not in enum"):
            validate_schema_hook(step, {"color": "purple"})

    def test_pass_enum_valid(self):
        step = {
            "id": "s1",
            "output": {
                "color": {"type": "string", "enum": ["red", "green"]},
            },
        }
        result = validate_schema_hook(step, {"color": "red"})
        assert result["color"] == "red"


class TestDoomLoopDetector:
    def test_exact_match_dedup(self):
        d = DoomLoopDetector()
        d.check("s1", "output A")
        with pytest.raises(DoomLoopError, match="exact duplicate"):
            d.check("s1", "output A")

    def test_retry_ceiling(self):
        d = DoomLoopDetector(max_retries=3)
        d.check("s1", "short")
        d.check("s1", "a medium length string here")
        d.check("s1", "an even longer string to avoid length anomaly detection")
        with pytest.raises(DoomLoopError, match="max retries"):
            d.check("s1", "yet another completely different output string with different length")

    def test_length_anomaly(self):
        d = DoomLoopDetector(max_retries=10, length_variance_pct=5.0)
        d.check("s1", "a" * 100)
        d.check("s1", "b" * 101)
        with pytest.raises(DoomLoopError, match="length variance"):
            d.check("s1", "c" * 100)

    def test_reset_clears_history(self):
        d = DoomLoopDetector()
        d.check("s1", "output")
        d.reset("s1")
        # Should not raise — history is cleared
        d.check("s1", "output")

    def test_different_steps_independent(self):
        d = DoomLoopDetector()
        d.check("s1", "same")
        d.check("s2", "same")  # Different step — no doom loop


class TestLogIOHook:
    def test_pre_phase_returns_entry(self):
        step = {"id": "s1", "name": "Test", "type": "tool_call"}
        entry = log_io_hook(step, "pre", {"key": "val"}, "exec-1")
        assert entry["phase"] == "pre"
        assert entry["step_id"] == "s1"
        assert entry["input"] == {"key": "val"}

    def test_post_phase_returns_entry(self):
        step = {"id": "s1", "name": "Test", "type": "tool_call"}
        entry = log_io_hook(step, "post", {"result": 42}, "exec-1")
        assert entry["phase"] == "post"
        assert entry["output"] == {"result": 42}

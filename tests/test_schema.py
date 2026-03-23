"""Tests for flow schema validation."""

import pytest
import yaml

from engine.schema import FlowValidationError, load_flow_file, validate_flow


def _minimal_flow(**overrides):
    """Build a minimal valid flow dict with optional overrides."""
    flow = {
        "flow": {
            "id": "test-flow",
            "version": "1.0",
            "steps": [
                {
                    "id": "step_one",
                    "name": "Step One",
                    "type": "tool_call",
                    "tool": "echo",
                }
            ],
            **overrides,
        }
    }
    return flow


class TestValidateFlow:
    def test_minimal_valid_flow(self):
        data = _minimal_flow()
        result = validate_flow(data)
        assert result["flow"]["id"] == "test-flow"

    def test_missing_flow_key(self):
        with pytest.raises(FlowValidationError):
            validate_flow({"not_flow": {}})

    def test_missing_required_fields(self):
        with pytest.raises(FlowValidationError):
            validate_flow({"flow": {"id": "x"}})

    def test_empty_steps(self):
        with pytest.raises(FlowValidationError):
            validate_flow({"flow": {"id": "x", "version": "1", "steps": []}})

    def test_invalid_step_type(self):
        with pytest.raises(FlowValidationError):
            validate_flow(
                {
                    "flow": {
                        "id": "x",
                        "version": "1",
                        "steps": [
                            {"id": "s", "name": "S", "type": "invalid_type"}
                        ],
                    }
                }
            )

    def test_duplicate_step_ids(self):
        with pytest.raises(FlowValidationError, match="Duplicate step id"):
            validate_flow(
                {
                    "flow": {
                        "id": "x",
                        "version": "1",
                        "steps": [
                            {"id": "dup", "name": "A", "type": "tool_call", "tool": "a"},
                            {"id": "dup", "name": "B", "type": "tool_call", "tool": "b"},
                        ],
                    }
                }
            )

    def test_branch_target_must_exist(self):
        with pytest.raises(FlowValidationError, match="does not match"):
            validate_flow(
                {
                    "flow": {
                        "id": "x",
                        "version": "1",
                        "steps": [
                            {
                                "id": "br",
                                "name": "Branch",
                                "type": "branch",
                                "conditions": [
                                    {"if": "True", "goto": "nonexistent"}
                                ],
                            }
                        ],
                    }
                }
            )

    def test_tool_call_requires_tool(self):
        with pytest.raises(FlowValidationError, match="tool_call step must have"):
            validate_flow(
                {
                    "flow": {
                        "id": "x",
                        "version": "1",
                        "steps": [
                            {"id": "tc", "name": "TC", "type": "tool_call"}
                        ],
                    }
                }
            )

    def test_llm_requires_prompt(self):
        with pytest.raises(FlowValidationError, match="prompt_template"):
            validate_flow(
                {
                    "flow": {
                        "id": "x",
                        "version": "1",
                        "steps": [
                            {"id": "lm", "name": "LM", "type": "llm"}
                        ],
                    }
                }
            )

    def test_budget_config(self):
        data = _minimal_flow(
            config={"budget": {"max_cost_usd": 5.0, "warn_at_pct": 80, "track_by": ["flow"]}}
        )
        result = validate_flow(data)
        assert result["flow"]["config"]["budget"]["max_cost_usd"] == 5.0

    def test_secrets_config(self):
        data = _minimal_flow(
            secrets=[
                {"name": "API_KEY", "required": True, "description": "test"},
                {"name": "OPT_KEY", "required": False},
            ]
        )
        result = validate_flow(data)
        assert len(result["flow"]["secrets"]) == 2

    def test_on_error_config(self):
        data = _minimal_flow(
            on_error={
                "default": "pause_and_notify",
                "transient": {"action": "retry", "max": 3, "backoff": "exponential"},
                "max_retries": 5,
            }
        )
        result = validate_flow(data)
        assert result["flow"]["on_error"]["max_retries"] == 5


class TestLoadFlowFile:
    def test_load_website_health_check(self, tmp_path):
        # Copy the real flow file
        import shutil
        src = "flows/website-health-check.yaml"
        dst = tmp_path / "flow.yaml"
        shutil.copy(src, dst)
        data = load_flow_file(str(dst))
        assert data["flow"]["id"] == "website-health-check"
        assert len(data["flow"]["steps"]) == 5

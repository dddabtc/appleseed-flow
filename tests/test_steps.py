"""Tests for step type implementations."""

import pytest

from engine.errors import FlowError
from engine.steps.branch import execute_branch
from engine.steps.tool_call import (
    clear_tools,
    execute_tool_call,
    register_tool,
)


class TestToolCall:
    def setup_method(self):
        clear_tools()

    def teardown_method(self):
        clear_tools()

    def test_execute_registered_tool(self):
        register_tool("echo", lambda inp: {"echoed": inp.get("msg", "")})
        step = {"id": "s1", "type": "tool_call", "tool": "echo", "input": {"msg": "hi"}}
        result = execute_tool_call(step, {})
        assert result == {"echoed": "hi"}

    def test_missing_tool_raises(self):
        step = {"id": "s1", "type": "tool_call", "tool": "nonexistent"}
        with pytest.raises(FlowError, match="not found"):
            execute_tool_call(step, {})

    def test_no_tool_field_raises(self):
        step = {"id": "s1", "type": "tool_call"}
        with pytest.raises(FlowError, match="no 'tool' field"):
            execute_tool_call(step, {})

    def test_tool_exception_classified(self):
        def bad_tool(inp):
            raise TimeoutError("connection timed out")

        register_tool("bad", bad_tool)
        step = {"id": "s1", "type": "tool_call", "tool": "bad"}
        with pytest.raises(FlowError) as exc_info:
            execute_tool_call(step, {})
        assert exc_info.value.error_type.value == "transient"

    def test_tool_must_return_dict(self):
        register_tool("bad_return", lambda inp: "not a dict")
        step = {"id": "s1", "type": "tool_call", "tool": "bad_return"}
        with pytest.raises(FlowError, match="must return dict"):
            execute_tool_call(step, {})


class TestBranch:
    def test_first_matching_condition(self):
        step = {
            "id": "br",
            "type": "branch",
            "conditions": [
                {"if": "x > 10", "goto": "high"},
                {"if": "x > 5", "goto": "medium"},
                {"else": True, "goto": "low"},
            ],
        }
        assert execute_branch(step, {"x": 15}) == "high"
        assert execute_branch(step, {"x": 7}) == "medium"
        assert execute_branch(step, {"x": 2}) == "low"

    def test_no_match_raises(self):
        step = {
            "id": "br",
            "type": "branch",
            "conditions": [
                {"if": "x > 100", "goto": "never"},
            ],
        }
        with pytest.raises(FlowError, match="No branch condition matched"):
            execute_branch(step, {"x": 1})

    def test_empty_conditions_raises(self):
        step = {"id": "br", "type": "branch", "conditions": []}
        with pytest.raises(FlowError, match="no conditions"):
            execute_branch(step, {})

    def test_forbidden_expressions(self):
        step = {
            "id": "br",
            "type": "branch",
            "conditions": [{"if": "__import__('os')", "goto": "bad"}],
        }
        with pytest.raises(FlowError, match="Forbidden"):
            execute_branch(step, {})

    def test_http_status_branching(self):
        """Simulate the website health check branch logic."""
        step = {
            "id": "evaluate",
            "type": "branch",
            "conditions": [
                {"if": "status_code >= 200 and status_code < 300", "goto": "healthy"},
                {"if": "status_code >= 500", "goto": "down"},
                {"else": True, "goto": "degraded"},
            ],
        }
        assert execute_branch(step, {"status_code": 200}) == "healthy"
        assert execute_branch(step, {"status_code": 204}) == "healthy"
        assert execute_branch(step, {"status_code": 500}) == "down"
        assert execute_branch(step, {"status_code": 503}) == "down"
        assert execute_branch(step, {"status_code": 404}) == "degraded"
        assert execute_branch(step, {"status_code": 301}) == "degraded"

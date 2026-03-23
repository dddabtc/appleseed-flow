"""Tests for the flow runner — integration tests."""

import pytest

from engine.errors import FlowError
from engine.runner import FlowRunner
from engine.state import SQLiteStateStore
from engine.steps.tool_call import clear_tools, register_tool


@pytest.fixture
def runner(tmp_path):
    store = SQLiteStateStore(tmp_path / "test.db")
    r = FlowRunner(store=store)
    yield r
    r.close()
    clear_tools()


def _health_check_flow(url="https://example.com"):
    """Build the website health check flow programmatically."""
    return {
        "flow": {
            "id": "website-health-check",
            "version": "1.0",
            "description": "Test health check",
            "inputs": {
                "url": {"type": "string", "required": True},
                "alert_channel": {"type": "string", "default": "stdout"},
            },
            "steps": [
                {
                    "id": "check_health",
                    "name": "HTTP Health Check",
                    "type": "tool_call",
                    "tool": "http_request",
                    "input": {
                        "method": "GET",
                        "url": "{{url}}",
                        "timeout_seconds": 10,
                    },
                    "output": {
                        "status_code": {"type": "integer"},
                        "response_time_ms": {"type": "integer"},
                        "body_snippet": {"type": "string"},
                    },
                },
                {
                    "id": "evaluate_status",
                    "name": "Evaluate Health",
                    "type": "branch",
                    "conditions": [
                        {"if": "status_code >= 200 and status_code < 300", "goto": "report_healthy"},
                        {"if": "status_code >= 500", "goto": "alert_down"},
                        {"else": True, "goto": "alert_degraded"},
                    ],
                },
                {
                    "id": "report_healthy",
                    "name": "Report Healthy",
                    "type": "tool_call",
                    "tool": "send_notification",
                    "input": {
                        "channel": "{{alert_channel}}",
                        "message": "✅ {{url}} is healthy ({{status_code}}, {{response_time_ms}}ms)",
                    },
                    "output": {
                        "notification_sent": {"type": "boolean"},
                    },
                    "terminal": True,
                },
                {
                    "id": "alert_down",
                    "name": "Alert Down",
                    "type": "tool_call",
                    "tool": "send_notification",
                    "input": {
                        "channel": "{{alert_channel}}",
                        "message": "🔴 {{url}} is DOWN ({{status_code}})",
                        "severity": "critical",
                    },
                    "output": {
                        "notification_sent": {"type": "boolean"},
                    },
                    "terminal": True,
                },
                {
                    "id": "alert_degraded",
                    "name": "Alert Degraded",
                    "type": "tool_call",
                    "tool": "send_notification",
                    "input": {
                        "channel": "{{alert_channel}}",
                        "message": "🟡 {{url}} returned {{status_code}}",
                        "severity": "warning",
                    },
                    "output": {
                        "notification_sent": {"type": "boolean"},
                    },
                    "terminal": True,
                },
            ],
            "on_error": {"default": "pause_and_notify", "max_retries": 2},
        }
    }


# Notifications captured during tests
_notifications: list[dict] = []


def _mock_http_request(inp):
    """Mock HTTP tool that returns configurable status codes."""
    url = inp.get("url", "")
    if "down" in url:
        return {"status_code": 503, "response_time_ms": 5000, "body_snippet": "Service Unavailable"}
    if "notfound" in url:
        return {"status_code": 404, "response_time_ms": 50, "body_snippet": "Not Found"}
    return {"status_code": 200, "response_time_ms": 42, "body_snippet": "OK"}


def _mock_send_notification(inp):
    """Mock notification tool that captures messages."""
    _notifications.append(inp)
    return {"notification_sent": True}


class TestFlowRunner:
    def setup_method(self):
        clear_tools()
        _notifications.clear()
        register_tool("http_request", _mock_http_request)
        register_tool("send_notification", _mock_send_notification)

    def test_healthy_site(self, runner):
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://example.com"},
        )
        assert state.status == "completed"
        assert state.data["status_code"] == 200
        assert len(_notifications) == 1
        assert "✅" in _notifications[0]["message"]

    def test_down_site(self, runner):
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://down.example.com"},
        )
        assert state.status == "completed"
        assert state.data["status_code"] == 503
        assert len(_notifications) == 1
        assert "🔴" in _notifications[0]["message"]

    def test_degraded_site(self, runner):
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://notfound.example.com"},
        )
        assert state.status == "completed"
        assert state.data["status_code"] == 404
        assert len(_notifications) == 1
        assert "🟡" in _notifications[0]["message"]

    def test_state_persisted(self, runner):
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://example.com"},
        )
        # Verify checkpoint exists in store
        checkpoint = runner.store.load_checkpoint(state.execution_id)
        assert checkpoint is not None
        assert checkpoint["status"] == "completed"

    def test_history_recorded(self, runner):
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://example.com"},
        )
        history = runner.store.get_history(state.execution_id)
        # Each step has pre + post entries
        # 3 steps executed (check_health, evaluate_status, report_healthy)
        assert len(history) == 6  # 3 steps × 2 (pre + post)

    def test_input_defaults(self, runner):
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://example.com"},
        )
        assert state.data.get("alert_channel") == "stdout"

    def test_missing_tool_fails(self, runner):
        clear_tools()
        # Don't register tools
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://example.com"},
        )
        assert state.status == "failed"
        assert "not found" in state.error


class TestResumeExecution:
    def setup_method(self):
        clear_tools()
        _notifications.clear()

    def test_resume_from_checkpoint(self, runner):
        """Test that we can resume a failed execution."""
        # First run — will fail because no tools
        state = runner.run(
            flow_data=_health_check_flow(),
            inputs={"url": "https://example.com"},
        )
        assert state.status == "failed"
        eid = state.execution_id

        # Now register tools and resume
        register_tool("http_request", _mock_http_request)
        register_tool("send_notification", _mock_send_notification)

        state2 = runner.run(
            flow_data=_health_check_flow(),
            execution_id=eid,
        )
        assert state2.status == "completed"


class TestLoadAndRunYAML:
    def setup_method(self):
        clear_tools()
        _notifications.clear()
        register_tool("http_request", _mock_http_request)
        register_tool("send_notification", _mock_send_notification)

    def test_run_from_yaml_file(self, runner):
        state = runner.run(
            flow_path="flows/website-health-check.yaml",
            inputs={"url": "https://example.com"},
        )
        assert state.status == "completed"
        assert state.data["status_code"] == 200

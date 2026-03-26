"""Tests for error taxonomy."""

from engine.errors import (
    BudgetExceededError,
    DoomLoopError,
    ErrorType,
    FlowError,
)


class TestErrorType:
    def test_from_http_401(self):
        assert ErrorType.from_http_status(401) == ErrorType.AUTH_FAILURE

    def test_from_http_403(self):
        assert ErrorType.from_http_status(403) == ErrorType.AUTH_FAILURE

    def test_from_http_429(self):
        assert ErrorType.from_http_status(429) == ErrorType.RATE_LIMIT

    def test_from_http_500(self):
        assert ErrorType.from_http_status(500) == ErrorType.TRANSIENT

    def test_from_http_503(self):
        assert ErrorType.from_http_status(503) == ErrorType.TRANSIENT

    def test_from_http_400(self):
        assert ErrorType.from_http_status(400) == ErrorType.FATAL

    def test_classify_timeout(self):
        assert ErrorType.classify(TimeoutError("timed out")) == ErrorType.TRANSIENT

    def test_classify_connection(self):
        assert ErrorType.classify(ConnectionError("refused")) == ErrorType.TRANSIENT

    def test_classify_auth(self):
        assert ErrorType.classify(Exception("unauthorized")) == ErrorType.AUTH_FAILURE

    def test_classify_rate_limit(self):
        assert ErrorType.classify(Exception("rate limit exceeded")) == ErrorType.RATE_LIMIT

    def test_classify_unknown(self):
        assert ErrorType.classify(Exception("something weird")) == ErrorType.FATAL


class TestFlowError:
    def test_str_representation(self):
        err = FlowError(
            error_type=ErrorType.TRANSIENT,
            message="network timeout",
            step_id="step_1",
        )
        s = str(err)
        assert "[transient]" in s
        assert "step=step_1" in s
        assert "network timeout" in s

    def test_to_dict(self):
        err = FlowError(
            error_type=ErrorType.FATAL,
            message="boom",
            step_id="s1",
            retryable=False,
        )
        d = err.to_dict()
        assert d["error_type"] == "fatal"
        assert d["message"] == "boom"
        assert d["retryable"] is False


class TestBudgetExceededError:
    def test_message(self):
        err = BudgetExceededError(spent=4.50, limit=5.00, step_id="llm_step")
        assert "budget_exceeded" in str(err)
        assert err.error_type == ErrorType.FATAL


class TestDoomLoopError:
    def test_message(self):
        err = DoomLoopError(step_id="s1", reason="exact duplicate")
        assert "doom_loop_detected" in str(err)
        assert err.error_type == ErrorType.FATAL

"""Error taxonomy for Appleseed Flow Engine.

Five error types, each with a default recovery action.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class ErrorType(str, Enum):
    """Structured error classification."""

    TRANSIENT = "transient"           # network timeout, 5xx, etc.
    AUTH_FAILURE = "auth_failure"     # 401/403, expired token
    RATE_LIMIT = "rate_limit"        # 429, quota exceeded
    SCHEMA_VIOLATION = "schema_violation"  # output doesn't match schema
    FATAL = "fatal"                  # unrecoverable

    @classmethod
    def from_http_status(cls, status: int) -> "ErrorType":
        """Classify an HTTP status code."""
        if status == 401 or status == 403:
            return cls.AUTH_FAILURE
        if status == 429:
            return cls.RATE_LIMIT
        if 500 <= status < 600:
            return cls.TRANSIENT
        if 400 <= status < 500:
            return cls.FATAL
        return cls.TRANSIENT

    @classmethod
    def classify(cls, exc: Exception) -> "ErrorType":
        """Best-effort classification of a Python exception."""
        name = type(exc).__name__.lower()
        msg = str(exc).lower()

        if "timeout" in name or "timeout" in msg:
            return cls.TRANSIENT
        if "connection" in name or "network" in msg:
            return cls.TRANSIENT
        if "auth" in msg or "unauthorized" in msg or "forbidden" in msg:
            return cls.AUTH_FAILURE
        if "rate" in msg and "limit" in msg:
            return cls.RATE_LIMIT
        if "429" in msg:
            return cls.RATE_LIMIT
        if "schema" in msg or "validation" in msg:
            return cls.SCHEMA_VIOLATION

        return cls.FATAL


@dataclass
class FlowError(Exception):
    """Typed error raised during flow execution."""

    error_type: ErrorType
    message: str
    step_id: Optional[str] = None
    retryable: bool = False
    detail: Optional[dict] = None

    def __str__(self) -> str:
        prefix = f"[{self.error_type.value}]"
        if self.step_id:
            prefix += f" step={self.step_id}"
        return f"{prefix} {self.message}"

    def to_dict(self) -> dict:
        return {
            "error_type": self.error_type.value,
            "message": self.message,
            "step_id": self.step_id,
            "retryable": self.retryable,
            "detail": self.detail,
        }


class BudgetExceededError(FlowError):
    """Raised when cost budget is exceeded."""

    def __init__(self, spent: float, limit: float, step_id: str | None = None):
        super().__init__(
            error_type=ErrorType.FATAL,
            message=f"budget_exceeded: spent ${spent:.4f} of ${limit:.2f} limit",
            step_id=step_id,
            retryable=False,
            detail={"spent_usd": spent, "limit_usd": limit},
        )


class DoomLoopError(FlowError):
    """Raised when a doom loop is detected."""

    def __init__(self, step_id: str, reason: str):
        super().__init__(
            error_type=ErrorType.FATAL,
            message=f"doom_loop_detected: {reason}",
            step_id=step_id,
            retryable=False,
        )

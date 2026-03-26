"""Hook: doom loop detection.

v1 strategy (simple, effective):
1. Exact-match dedup — same output twice in a row
2. Output length anomaly — length varies <5% across 3+ retries
3. Step retry counter — hard ceiling (default 5)

v2 (deferred): embedding-based similarity for subtle loops.
"""

from __future__ import annotations

from typing import Any

from engine.errors import DoomLoopError


class DoomLoopDetector:
    """Tracks per-step output history and detects doom loops."""

    def __init__(self, max_retries: int = 5, length_variance_pct: float = 5.0, global_call_limit: int | None = None):
        self.max_retries = max_retries
        self.length_variance_pct = length_variance_pct
        self.global_call_limit = global_call_limit
        self.global_calls = 0
        # step_id → list of output strings
        self._history: dict[str, list[str]] = {}

    def check(self, step_id: str, output: str) -> None:
        """Check for doom loop. Raises DoomLoopError if detected."""
        history = self._history.setdefault(step_id, [])
        history.append(output)
        self.global_calls += 1

        if self.global_call_limit is not None and self.global_calls > self.global_call_limit:
            raise DoomLoopError(step_id=step_id, reason=f"exceeded global LLM call limit ({self.global_call_limit})")

        # 1. Hard retry ceiling
        if len(history) > self.max_retries:
            raise DoomLoopError(
                step_id=step_id,
                reason=f"exceeded max retries ({self.max_retries})",
            )

        # 2. Exact-match dedup (same output twice in a row)
        if len(history) >= 2 and history[-1] == history[-2]:
            raise DoomLoopError(
                step_id=step_id,
                reason="exact duplicate output on consecutive retries",
            )

        # 3. Output length anomaly (<5% variance across 3+ retries)
        if len(history) >= 3:
            lengths = [len(h) for h in history[-3:]]
            if lengths[0] > 0:
                avg = sum(lengths) / len(lengths)
                max_dev = max(abs(l - avg) for l in lengths)
                if avg > 0 and (max_dev / avg) * 100 < self.length_variance_pct:
                    raise DoomLoopError(
                        step_id=step_id,
                        reason=f"output length variance <{self.length_variance_pct}% "
                        f"across {len(lengths)} retries (lengths: {lengths})",
                    )

    def reset(self, step_id: str) -> None:
        """Reset history for a step (e.g., after successful advance)."""
        self._history.pop(step_id, None)

    def reset_all(self) -> None:
        """Reset all history."""
        self._history.clear()


def doom_loop_hook(
    detector: DoomLoopDetector,
    step_id: str,
    output: Any,
) -> None:
    """Convenience function for use as a hook.

    Converts output to string for comparison.
    """
    output_str = str(output) if not isinstance(output, str) else output
    detector.check(step_id, output_str)

"""Step type: parallel — execute nested steps concurrently and join results."""

from __future__ import annotations

import asyncio
import inspect
from typing import Any, Awaitable, Callable, Union

from engine.errors import ErrorType, FlowError


TaskFactory = Callable[[dict[str, Any], dict[str, Any]], Union[Awaitable[Any], Any]]


def execute_parallel(
    step: dict[str, Any],
    state_data: dict[str, Any],
    execute_branch: TaskFactory,
) -> Awaitable[dict[str, Any]]:
    """Return a coroutine that runs branches concurrently with a simple join strategy."""

    async def _run_parallel() -> dict[str, Any]:
        branches = step.get("branches", [])
        if not branches:
            raise FlowError(ErrorType.FATAL, "Parallel step requires branches", step.get("id"))

        async def _run(branch: dict[str, Any]) -> tuple[str, Any]:
            try:
                result = execute_branch(branch, dict(state_data))
                if inspect.isawaitable(result):
                    result = await result
                return branch.get("id", "branch"), result
            except Exception as exc:  # pragma: no cover - normalized below
                return branch.get("id", "branch"), exc

        raw_results = dict(await asyncio.gather(*[_run(branch) for branch in branches]))
        failures = {name: str(result) for name, result in raw_results.items() if isinstance(result, Exception)}
        successes = {name: result for name, result in raw_results.items() if not isinstance(result, Exception)}
        strategy = step.get("join_strategy", "all")

        if strategy == "all" and failures:
            raise FlowError(ErrorType.TRANSIENT, f"Parallel branches failed: {failures}", step.get("id"), retryable=True)
        if strategy == "any" and not successes:
            raise FlowError(ErrorType.FATAL, "Parallel any strategy received no successful branch", step.get("id"))
        if strategy == "n_of_m":
            required = int(step.get("required_successes", len(branches)))
            if len(successes) < required:
                raise FlowError(
                    ErrorType.FATAL,
                    f"Parallel n_of_m expected {required} successes, got {len(successes)}",
                    step.get("id"),
                )

        return {
            step.get("result_key", "parallel_results"): successes,
            "parallel_failures": failures,
        }

    return _run_parallel()

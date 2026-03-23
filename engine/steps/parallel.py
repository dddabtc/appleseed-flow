"""Step type: parallel — execute callables concurrently with join strategy."""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from engine.errors import ErrorType, FlowError

TaskFactory = Callable[[dict[str, Any], dict[str, Any]], Awaitable[Any]]


async def execute_parallel(step: dict[str, Any], state_data: dict[str, Any], task_factory: TaskFactory | None = None) -> dict[str, Any]:
    branches = step.get("branches", [])
    if not branches:
        raise FlowError(ErrorType.FATAL, "Parallel step requires branches", step.get("id"))
    if task_factory is None:
        raise FlowError(ErrorType.FATAL, "Parallel step requires task_factory", step.get("id"))

    tasks = [asyncio.create_task(task_factory(branch, state_data)) for branch in branches]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [str(r) for r in results if isinstance(r, Exception)]
    strategy = step.get("join_strategy", "all")

    if strategy == "all" and failures:
        raise FlowError(ErrorType.TRANSIENT, f"Parallel branches failed: {failures}", step.get("id"), retryable=True)
    if strategy == "any" and not successes:
        raise FlowError(ErrorType.FATAL, "Parallel any strategy received no successful branch", step.get("id"))
    if strategy == "n_of_m":
        required = int(step.get("required_successes", len(branches)))
        if len(successes) < required:
            raise FlowError(ErrorType.FATAL, f"Parallel n_of_m expected {required} successes, got {len(successes)}", step.get("id"))

    return {"parallel_results": successes, "parallel_failures": failures}

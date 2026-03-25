"""evaluate_fn — Glue between autoresearch loop and SOPBench evaluation.

Implements the bridge function that InnerLoop.run_round() calls.
Compiles bank tasks via atlas-flow compiler, runs them through FlowRunner,
collects pass/fail scores, and runs failure classification.

Usage:
    from engine.autoresearch.evaluate_fn import make_evaluate_fn

    eval_fn = make_evaluate_fn(
        llm_url="http://192.168.1.136:11434",
        llm_model="ollama/qwen3.5:9b",
        tasks_path="data/bank_tasks.json",
    )

    # InnerLoop calls: eval_fn(count=5, mode="smoke")
    score, details = eval_fn(count=5, mode="smoke")
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.sopbench import load_bank_tasks, compile_task_to_flow, register_bank_tools, flatten_tasks
from engine.runner import FlowRunner

logger = logging.getLogger("atlas_flow.autoresearch.evaluate_fn")

# Subset sizes
SUBSET_SIZES = {
    "smoke": 5,
    "poc": 20,
    "full": None,  # all tasks
}

# Deterministic seed ordering for reproducible subsets
# Group by task name, take first N variants per task for smoke,
# first M total for poc, all for full.


def _select_subset(
    flat_tasks: list[dict[str, Any]],
    count: int | None,
    mode: str,
) -> list[dict[str, Any]]:
    """Select a task subset for the given mode.

    Strategy:
    - smoke: Take first `count` tasks (deterministic, spread across task names)
    - poc: Take first `count` tasks
    - full: Take all tasks
    """
    if count is None or count >= len(flat_tasks):
        return list(flat_tasks)

    # For smoke, try to get even coverage across task names
    if mode == "smoke":
        # Group by task name
        by_name: dict[str, list[dict]] = {}
        for t in flat_tasks:
            by_name.setdefault(t["task_name"], []).append(t)

        selected = []
        names = sorted(by_name.keys())
        idx = 0
        while len(selected) < count and idx < 100:  # safety bound
            for name in names:
                if len(selected) >= count:
                    break
                variants = by_name[name]
                pick = idx % len(variants)
                if pick < len(variants):
                    candidate = variants[pick]
                    # Avoid duplicates
                    if candidate not in selected:
                        selected.append(candidate)
            idx += 1
        return selected[:count]

    # For poc and others, just take first N
    return flat_tasks[:count]


class EvaluateFn:
    """Callable that matches InnerLoop's evaluate_fn(count, mode) → (score, details) signature."""

    def __init__(
        self,
        llm_url: str = "http://192.168.1.136:11434",
        llm_model: str = "ollama/qwen3.5:9b",
        tasks_path: str = "data/bank_tasks.json",
        project_dir: str = ".",
        think: bool = False,
        max_retries: int = 3,
        timeout_per_task: float = 120.0,
    ):
        self.llm_url = llm_url
        self.llm_model = llm_model
        self.tasks_path = Path(tasks_path)
        self.project_dir = Path(project_dir)
        self.think = think
        self.max_retries = max_retries
        self.timeout_per_task = timeout_per_task

        # Preload tasks
        self._all_tasks = load_bank_tasks(self.tasks_path)
        self._flat_tasks = flatten_tasks(self._all_tasks)
        logger.info(
            "EvaluateFn initialized: %d task names, %d variants",
            len(self._all_tasks),
            len(self._flat_tasks),
        )

    def __call__(
        self,
        count: int | None = None,
        mode: str = "full",
    ) -> tuple[float, dict[str, Any]]:
        """Run SOPBench evaluation on a task subset.

        Args:
            count: Number of tasks to run (None = all).
            mode: "smoke", "poc", or "full".

        Returns:
            (pass_rate, details) tuple.
            pass_rate: 0.0 to 1.0
            details: Dict with task_results, error_breakdown, etc.
        """
        subset = _select_subset(self._flat_tasks, count, mode)
        logger.info("evaluate_fn: mode=%s, count=%s, running %d tasks", mode, count, len(subset))

        # Wire LLM
        self._wire_llm()

        # Register bank tools
        register_bank_tools()

        task_results: list[dict[str, Any]] = []
        passed = 0
        failed = 0

        for i, task in enumerate(subset):
            task_name = task["task_name"]
            variant = task["variant_index"]
            label = f"{task_name}_v{variant}"

            logger.info("  [%d/%d] Running %s", i + 1, len(subset), label)

            result = self._run_single_task(task, task_name, variant, label)
            task_results.append(result)

            if result["status"] == "completed":
                passed += 1
            else:
                failed += 1

        total = len(subset)
        pass_rate = passed / total if total > 0 else 0.0

        # Build error breakdown
        error_breakdown: dict[str, int] = {}
        for tr in task_results:
            if tr["status"] != "completed":
                err = tr.get("error_type", "unknown")
                error_breakdown[err] = error_breakdown.get(err, 0) + 1

        # Run failure classification on failed tasks
        failures = []
        # Build classify_batch-compatible input: (label, task_instance, tool_calls) tuples
        classify_input = []
        for tr in task_results:
            task_data = tr.get("_task_data", {})
            tool_calls = tr.get("_tool_calls", [])
            classify_input.append((tr["label"], task_data, tool_calls))

            if tr["status"] != "completed":
                failures.append({
                    "task_label": tr["label"],
                    "task_name": tr["task_name"],
                    "variant": tr["variant"],
                    "error": tr.get("error", "unknown"),
                    "error_type": tr.get("error_type", "unknown"),
                    "status": tr["status"],
                })

        # Run batch classification if we have task data
        failure_classification = {}
        if classify_input:
            try:
                from engine.autoresearch.failure_classifier import classify_batch
                failure_classification = classify_batch(classify_input)
            except Exception as exc:
                logger.warning("Failure classification failed: %s", exc)

        details = {
            "task_results": task_results,
            "total_tasks": total,
            "passed": passed,
            "failed": failed,
            "error_breakdown": error_breakdown,
            "failures": failures,
            "failure_classification": failure_classification,
            "mode": mode,
            "subset": mode,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        logger.info(
            "evaluate_fn done: mode=%s, pass_rate=%.4f (%d/%d)",
            mode, pass_rate, passed, total,
        )

        return pass_rate, details

    def _run_single_task(
        self,
        task: dict[str, Any],
        task_name: str,
        variant: int,
        label: str,
    ) -> dict[str, Any]:
        """Run a single task through the compiler → runner pipeline.

        Returns dict with status, error, error_type, elapsed_seconds, label, task_name, variant.
        """
        t0 = time.time()

        try:
            # Compile task to flow
            flow_data = compile_task_to_flow(task, task_name, variant)

            # Run through FlowRunner
            runner = FlowRunner(db_path=":memory:")
            try:
                state = runner.run(flow_data=flow_data, inputs={})
            finally:
                runner.close()

            elapsed = time.time() - t0

            # Extract tool calls from state data for failure classification
            tool_calls = []
            for step in flow_data["flow"]["steps"]:
                if step["type"] == "tool_call":
                    tool_calls.append({"name": step["tool"]})

            return {
                "label": label,
                "task_name": task_name,
                "variant": variant,
                "status": state.status,
                "error": state.error,
                "error_type": state.error_type,
                "elapsed_seconds": round(elapsed, 2),
                "_task_data": task,
                "_tool_calls": tool_calls,
            }

        except Exception as exc:
            elapsed = time.time() - t0
            logger.error("  Task %s failed with exception: %s", label, exc)
            return {
                "label": label,
                "task_name": task_name,
                "variant": variant,
                "status": "failed",
                "error": str(exc),
                "error_type": "exception",
                "elapsed_seconds": round(elapsed, 2),
                "_task_data": task,
                "_tool_calls": [],
            }

    def _wire_llm(self) -> None:
        """Wire the LLM adapter for this evaluation run."""
        from engine.llm_litellm import wire_litellm
        wire_litellm(
            model=self.llm_model,
            api_base=self.llm_url,
            think=self.think,
        )

    def run_full_evaluation(self) -> dict[str, Any]:
        """Run all three phases and return comprehensive results.

        Returns dict with smoke, poc, and full results.
        """
        results = {}

        for mode in ("smoke", "poc", "full"):
            expected_size = SUBSET_SIZES[mode]
            score, details = self(count=expected_size, mode=mode)
            results[mode] = {
                "pass_rate": score,
                "total_tasks": details["total_tasks"],
                "passed": details["passed"],
                "failed": details["failed"],
                "error_breakdown": details["error_breakdown"],
            }

            # Early abort on smoke failure
            if mode == "smoke" and score == 0.0:
                logger.warning("Smoke test failed — aborting full evaluation")
                results["poc"] = {"pass_rate": 0.0, "skipped": True}
                results["full"] = {"pass_rate": 0.0, "skipped": True}
                break

        return results


def make_evaluate_fn(
    llm_url: str = "http://192.168.1.136:11434",
    llm_model: str = "ollama/qwen3.5:9b",
    tasks_path: str = "data/bank_tasks.json",
    project_dir: str = ".",
    think: bool = False,
) -> EvaluateFn:
    """Factory function to create an evaluate_fn for InnerLoop.

    Usage:
        eval_fn = make_evaluate_fn()
        loop = InnerLoop(baseline_score=0.65, target_threshold=0.05)
        loop.run_round(round_num=0, evaluate_fn=eval_fn)
    """
    return EvaluateFn(
        llm_url=llm_url,
        llm_model=llm_model,
        tasks_path=tasks_path,
        project_dir=project_dir,
        think=think,
    )


# ── Standalone smoke test ─────────────────────────────────────────────

def smoke_test(tasks_path: str = "data/bank_tasks.json") -> None:
    """Quick smoke test: run 1 task to verify the glue works.

    Usage:
        python -m engine.autoresearch.evaluate_fn
    """
    import sys
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    print("=== evaluate_fn smoke test ===")

    # Load tasks
    tasks = load_bank_tasks(tasks_path)
    flat = flatten_tasks(tasks)
    print(f"Loaded {len(flat)} task variants from {len(tasks)} task names")

    # Pick first task
    task = flat[0]
    task_name = task["task_name"]
    variant = task["variant_index"]
    print(f"Running: {task_name} v{variant}")

    # Compile
    flow_data = compile_task_to_flow(task, task_name, variant)
    print(f"Compiled flow: {flow_data['flow']['id']}")
    print(f"Steps: {len(flow_data['flow']['steps'])}")

    # Register tools
    register_bank_tools()

    # Wire mock LLM (for smoke test, don't need real LLM)
    from engine.llm_mock import wire_mock_llm
    wire_mock_llm()
    print("Wired mock LLM")

    # Run
    runner = FlowRunner(db_path=":memory:")
    try:
        state = runner.run(flow_data=flow_data, inputs={})
        print(f"Status: {state.status}")
        if state.error:
            print(f"Error: {state.error}")
    finally:
        runner.close()

    print("=== smoke test complete ===")


if __name__ == "__main__":
    smoke_test()

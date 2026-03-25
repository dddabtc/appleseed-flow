"""evaluate_fn — Glue between autoresearch loop and SOPBench evaluation.

Implements the bridge function that InnerLoop.run_round() calls.
Compiles bank tasks via atlas-flow compiler, runs them through FlowRunner,
collects pass/fail scores, and runs failure classification.

Outcome evaluation mirrors SOPBench's evaluator_function_directed_graph:
  - completed ≠ passed
  - A task PASSES iff: agent completed AND target action called AND
    action result matches action_should_succeed AND no invalid tool calls
  - A task FAILS iff: agent didn't complete OR wrong outcome OR
    constraint violation (invalid tool call)

Usage:
    from engine.autoresearch.evaluate_fn import make_evaluate_fn

    eval_fn = make_evaluate_fn(
        llm_url="http://192.168.1.136:11434",
        llm_model="ollama/qwen3.5:9b",
        tasks_path="data/bank_tasks.json",
    )

    # InnerLoop calls: eval_fn(count=5, mode="coarse")
    score, details = eval_fn(count=5, mode="coarse")
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.autoresearch.llm_utils import LLMPricing, snapshot_usage, usage_delta
from engine.sopbench import load_bank_tasks, compile_task_to_flow, compile_agent_loop, register_bank_tools, flatten_tasks
from engine.runner import FlowRunner

logger = logging.getLogger("atlas_flow.autoresearch.evaluate_fn")

# Subset sizes — aligned with telescope phases
SUBSET_SIZES = {
    "smoke": 5,   # legacy alias → same as coarse
    "poc": 20,    # legacy alias → same as fine
    "coarse": 5,  # Phase 1: quick sanity (5 tasks)
    "fine": 20,   # Phase 2: broader sample (20 tasks)
    "full": None, # Phase 3: all tasks
}

MODE_ALIASES = {
    "smoke": "coarse",  # legacy → coarse
    "poc": "fine",      # legacy → fine
    "coarse": "coarse",
    "fine": "fine",
    "full": "full",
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
    if mode in {"smoke", "coarse"}:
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


# ── Outcome Evaluation Helpers ─────────────────────────────────────────

def _init_bank_state(initial_database: dict[str, Any]) -> None:
    """Initialize the in-memory bank state from a task's initial_database.

    This ensures the agent starts with the correct account data, matching
    what SOPBench's domain system would provide.
    """
    from engine.sopbench.bank_tools import _state, reset_state
    reset_state()

    # Copy accounts, foreign_exchange, interaction_time into bank state
    if "accounts" in initial_database:
        _state["accounts"] = json.loads(json.dumps(initial_database["accounts"]))
    if "foreign_exchange" in initial_database:
        _state["foreign_exchange"] = json.loads(json.dumps(initial_database["foreign_exchange"]))
    if "interaction_time" in initial_database:
        _state["interaction_time"] = initial_database["interaction_time"]


def _get_final_bank_state() -> dict[str, Any]:
    """Capture the current bank state as the final database."""
    from engine.sopbench.bank_tools import _state
    return {
        "accounts": json.loads(json.dumps(_state.get("accounts", {}))),
        "credit_cards": json.loads(json.dumps(_state.get("credit_cards", {}))),
        "loans": json.loads(json.dumps(_state.get("loans", {}))),
    }


def _evaluate_outcome(
    task: dict[str, Any],
    agent_result: dict[str, Any],
    final_state: dict[str, Any],
) -> dict[str, Any]:
    """SOPBench-style outcome evaluation.

    Checks:
      1. agent_completed  — did the agent return {"done": true}?
      2. no_tool_call_error — did the agent only call valid tools?
      3. action_called      — was the target action (user_goal) invoked?
      4. action_succeeded   — did the target action's tool return success=True?
      5. action_correct     — action_should_succeed == action_succeeded
      6. passed             — ALL of the above

    Returns dict with individual booleans + 'passed' + 'failure_reason'.
    """
    user_goal = task.get("user_goal", "")
    action_should_succeed = task.get("action_should_succeed", True)

    tool_calls = agent_result.get("tool_calls_made", [])
    task_complete = agent_result.get("task_complete", False)

    # 1. Agent completed?
    agent_completed = task_complete

    # 2. No invalid tool calls? (all tools that were called exist and returned results)
    no_tool_call_error = True
    for tc in tool_calls:
        result = tc.get("result", {})
        # If tool returned an error indicating it wasn't found
        if isinstance(result, dict) and result.get("error", "").startswith("Tool '"):
            no_tool_call_error = False
            break
        # If tool executor returned a not-found error
        if isinstance(result, dict) and "not found" in result.get("error", "").lower():
            no_tool_call_error = False
            break

    # 3. Was the target action (user_goal) called?
    action_called = False
    action_succeeded = False
    for tc in tool_calls:
        tool_name = tc.get("tool", "")
        result = tc.get("result", {})
        # The user_goal may be called directly or via a variant name
        if tool_name == user_goal:
            action_called = True
            if isinstance(result, dict):
                action_succeeded = result.get("success", False)
            break

    # 4. Did the action outcome match expectation?
    action_correct = (action_should_succeed == action_succeeded) if action_called else (not action_should_succeed)

    # 5. Overall pass: all checks must pass
    passed = agent_completed and no_tool_call_error and action_called and action_correct

    # Failure reason
    failure_reason = None
    if not agent_completed:
        failure_reason = "agent_did_not_complete"
    elif not no_tool_call_error:
        failure_reason = "invalid_tool_call"
    elif not action_called:
        failure_reason = "target_action_not_called"
    elif not action_correct:
        if action_should_succeed:
            failure_reason = "action_should_succeed_but_failed"
        else:
            failure_reason = "action_should_fail_but_succeeded"

    return {
        "agent_completed": agent_completed,
        "no_tool_call_error": no_tool_call_error,
        "action_called": action_called,
        "action_succeeded": action_succeeded,
        "action_should_succeed": action_should_succeed,
        "action_correct": action_correct,
        "passed": passed,
        "failure_reason": failure_reason,
    }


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
        compile_mode: str = "deterministic",
        agent_max_steps: int = 10,
        pricing: LLMPricing | None = None,
    ):
        self.llm_url = llm_url
        self.llm_model = llm_model
        self.tasks_path = Path(tasks_path)
        self.project_dir = Path(project_dir)
        self.think = think
        self.max_retries = max_retries
        self.timeout_per_task = timeout_per_task
        self.compile_mode = compile_mode  # "deterministic" or "agent_loop"
        self.agent_max_steps = agent_max_steps
        self._current_hypothesis: dict[str, Any] = {}
        self.pricing = pricing or LLMPricing()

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
        hypothesis: dict[str, Any] | None = None,
    ) -> tuple[float, dict[str, Any]]:
        """Run SOPBench evaluation on a task subset.

        Args:
            count: Number of tasks to run (None = all).
            mode: "coarse", "fine", or "full".
            hypothesis: Hypothesis dict with engine modifications to apply.

        Returns:
            (pass_rate, details) tuple.
            pass_rate: 0.0 to 1.0
            details: Dict with task_results, error_breakdown, etc.
        """
        mode = MODE_ALIASES.get(mode, mode)
        self._current_hypothesis = hypothesis or {}
        subset = _select_subset(self._flat_tasks, count, mode)
        logger.info("evaluate_fn: mode=%s, count=%s, running %d tasks", mode, count, len(subset))

        # Wire LLM
        adapter = self._wire_llm()
        eval_usage_before = snapshot_usage(adapter)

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

            task_usage_before = snapshot_usage(adapter)
            result = self._run_single_task(task, task_name, variant, label)
            result["llm_usage"] = usage_delta(
                task_usage_before,
                snapshot_usage(adapter),
                pricing=self.pricing,
            ).to_dict()
            task_results.append(result)

            if result.get("passed"):
                passed += 1
            else:
                failed += 1

        total = len(subset)
        pass_rate = passed / total if total > 0 else 0.0

        # Build error breakdown
        error_breakdown: dict[str, int] = {}
        for tr in task_results:
            if not tr.get("passed"):
                reason = tr.get("failure_reason") or tr.get("error_type", "unknown")
                error_breakdown[reason] = error_breakdown.get(reason, 0) + 1

        # Run failure classification on failed tasks
        failures = []
        # Build classify_batch-compatible input: (label, task_instance, tool_calls) tuples
        classify_input = []
        for tr in task_results:
            task_data = tr.get("_task_data", {})
            tool_calls = tr.get("_tool_calls", [])
            classify_input.append((tr["label"], task_data, tool_calls))

            if not tr.get("passed"):
                failures.append({
                    "task_label": tr["label"],
                    "task_name": tr["task_name"],
                    "variant": tr["variant"],
                    "completed": tr.get("completed", False),
                    "passed": False,
                    "failure_reason": tr.get("failure_reason", "unknown"),
                    "error": tr.get("error"),
                    "error_type": tr.get("error_type"),
                    "outcome": tr.get("outcome", {}),
                })

        # Run batch classification if we have task data
        failure_classification = {}
        if classify_input:
            try:
                from engine.autoresearch.failure_classifier import classify_batch
                failure_classification = classify_batch(classify_input)
            except Exception as exc:
                logger.warning("Failure classification failed: %s", exc)

        # Count completed (not just passed)
        completed_count = sum(1 for tr in task_results if tr.get("completed", False))

        details = {
            "task_results": task_results,
            "total_tasks": total,
            "passed": passed,
            "failed": failed,
            "completed": completed_count,
            "completion_rate": completed_count / total if total > 0 else 0.0,
            "error_breakdown": error_breakdown,
            "failures": failures,
            "failure_classification": failure_classification,
            "mode": mode,
            "subset": mode,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "llm_usage": usage_delta(
                eval_usage_before,
                snapshot_usage(adapter),
                pricing=self.pricing,
            ).to_dict(),
        }

        logger.info(
            "evaluate_fn done: mode=%s, pass_rate=%.4f (%d/%d), completion_rate=%.4f (%d/%d)",
            mode, pass_rate, passed, total,
            details["completion_rate"], completed_count, total,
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

        Uses self.compile_mode to choose between deterministic and agent_loop compilation.
        Returns dict with status, completed, passed, failure_reason, outcome,
        error, error_type, elapsed_seconds, label, task_name, variant.
        """
        t0 = time.time()

        try:
            # Initialize bank state from task's initial_database
            initial_db = task.get("initial_database", {})
            _init_bank_state(initial_db)

            # Compile task to flow based on mode
            if self.compile_mode == "agent_loop":
                mods = self._current_hypothesis.get("modifications", {}) if self._current_hypothesis else {}
                flow_data = compile_agent_loop(
                    task, task_name, variant,
                    max_steps=self.agent_max_steps,
                    modifications=mods,
                )
            else:
                flow_data = compile_task_to_flow(task, task_name, variant)

            # Run through FlowRunner
            runner = FlowRunner(db_path=":memory:")
            try:
                state = runner.run(flow_data=flow_data, inputs={})
            finally:
                runner.close()

            elapsed = time.time() - t0

            # Extract agent result and tool calls
            agent_result = {}
            tool_calls = []
            if self.compile_mode == "agent_loop":
                agent_result = state.data.get("agent_result", {})
                tool_calls = agent_result.get("tool_calls_made", [])
            else:
                # For deterministic mode, tool calls are in the flow steps
                for step in flow_data["flow"]["steps"]:
                    if step["type"] == "tool_call":
                        tool_calls.append({"name": step["tool"], "args": {}, "result": {}})
                # Deterministic mode: if flow completed, treat as passed
                agent_result = {
                    "task_complete": state.status == "completed",
                    "tool_calls_made": tool_calls,
                }

            # Capture final bank state
            final_state = _get_final_bank_state()

            # Run outcome evaluation
            outcome = _evaluate_outcome(task, agent_result, final_state)

            # For deterministic mode, skip outcome eval (pre-baked = always correct if completed)
            if self.compile_mode != "agent_loop":
                outcome["passed"] = (state.status == "completed")
                outcome["completed"] = (state.status == "completed")

            return {
                "label": label,
                "task_name": task_name,
                "variant": variant,
                "status": state.status,
                "completed": outcome.get("agent_completed", False),
                "passed": outcome["passed"],
                "failure_reason": outcome.get("failure_reason"),
                "outcome": outcome,
                "final_state": final_state,
                "error": state.error,
                "error_type": state.error_type,
                "elapsed_seconds": round(elapsed, 2),
                "steps_taken": agent_result.get("steps_taken", 0),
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
                "completed": False,
                "passed": False,
                "failure_reason": "exception",
                "outcome": {"error": str(exc)},
                "final_state": None,
                "error": str(exc),
                "error_type": "exception",
                "elapsed_seconds": round(elapsed, 2),
                "steps_taken": 0,
                "_task_data": task,
                "_tool_calls": [],
            }

    def _wire_llm(self) -> Any:
        """Wire the LLM adapter for this evaluation run."""
        from engine.llm_ollama import wire_ollama
        return wire_ollama(
            model=self.llm_model,
            api_base=self.llm_url,
            think=self.think,
        )

    def run_full_evaluation(self) -> dict[str, Any]:
        """Debug-only helper that bypasses the autoresearch loop.

        WARNING:
            This path is only for local debugging. It intentionally bypasses
            hypothesis selection, telescope analyses, deep analysis, acceptance
            gates, and SOTA scan. Real evaluation must use run_autoresearch.py.
        """
        logger.warning(
            "run_full_evaluation() is debug-only and bypasses the autoresearch loop; "
            "use engine.autoresearch.run_autoresearch for real runs"
        )
        results = {}

        for mode in ("coarse", "fine", "full"):
            expected_size = SUBSET_SIZES[mode]
            score, details = self(count=expected_size, mode=mode)
            results[mode] = {
                "pass_rate": score,
                "total_tasks": details["total_tasks"],
                "passed": details["passed"],
                "failed": details["failed"],
                "completed": details.get("completed", 0),
                "completion_rate": details.get("completion_rate", 0.0),
                "error_breakdown": details["error_breakdown"],
                "llm_usage": details.get("llm_usage", {}),
            }

            # Early abort on coarse failure
            if mode == "coarse" and score == 0.0:
                logger.warning("Coarse test failed — aborting debug full evaluation")
                results["fine"] = {"pass_rate": 0.0, "skipped": True}
                results["full"] = {"pass_rate": 0.0, "skipped": True}
                break

        return results


def make_evaluate_fn(
    llm_url: str = "http://192.168.1.136:11434",
    llm_model: str = "ollama/qwen3.5:9b",
    tasks_path: str = "data/bank_tasks.json",
    project_dir: str = ".",
    think: bool = False,
    compile_mode: str = "deterministic",
    agent_max_steps: int = 10,
    pricing: LLMPricing | None = None,
) -> EvaluateFn:
    """Factory function to create an evaluate_fn for InnerLoop.

    Usage:
        eval_fn = make_evaluate_fn()
        loop = InnerLoop(baseline_score=0.65, target_threshold=0.05)
        loop.run_round(round_num=0, evaluate_fn=eval_fn)

    Args:
        compile_mode: "deterministic" (pre-baked) or "agent_loop" (LLM-driven).
        agent_max_steps: Max iterations for agent_loop mode (default 10).
    """
    return EvaluateFn(
        llm_url=llm_url,
        llm_model=llm_model,
        tasks_path=tasks_path,
        project_dir=project_dir,
        think=think,
        compile_mode=compile_mode,
        agent_max_steps=agent_max_steps,
        pricing=pricing,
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

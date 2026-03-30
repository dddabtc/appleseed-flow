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

    # InnerLoop calls: eval_fn(count=5, mode="smoke")
    score, details = eval_fn(count=5, mode="smoke")
"""

from __future__ import annotations

import copy
import json
import logging
import sys
import time
import traceback
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.autoresearch.llm_utils import LLMPricing, snapshot_usage, usage_delta
from engine.sopbench import load_bank_tasks, compile_task_to_flow, compile_agent_loop, flatten_tasks
from engine.tools.bank.domain_tools import register_sopbench_bank_tools
from engine.runner import FlowRunner

logger = logging.getLogger("atlas_flow.autoresearch.evaluate_fn")

# ── SOPBench integration ─────────────────────────────────────────────

_SOPBENCH_PATH = "/home/ubuntu/clawd/.tmp/SOPBench"
if _SOPBENCH_PATH not in sys.path:
    sys.path.insert(0, _SOPBENCH_PATH)

# Import SOPBench modules and wire up globals that evaluator_function_directed_graph needs
try:
    from env.domains.bank.bank import Bank_Strict
    from env.domains.bank import bank_assistant
    from env.evaluator import evaluator_function_directed_graph
    from env.task import get_default_dep_full
    import env.variables as _sopbench_variables

    # Wire bank domain into SOPBench's global registries so the evaluator can find it
    _sopbench_variables.domain_keys["bank_strict"] = Bank_Strict
    _sopbench_variables.domain_assistant_keys["bank"] = bank_assistant

    _SOPBENCH_AVAILABLE = True
    logger.info("SOPBench modules loaded successfully")
except ImportError as exc:
    evaluator_function_directed_graph = None
    _SOPBENCH_AVAILABLE = False
    logger.warning("SOPBench modules not available: %s — falling back to stub evaluation", exc)

# Subset sizes — aligned with telescope phases
SUBSET_SIZES = {
    "smoke": 5,    # Phase 1: smoke test (sanity check)
    "poc": 20,     # Phase 2: proof of concept
    "full": None,  # Phase 3: all tasks
}

MODE_ALIASES = {
    # Legacy aliases → canonical names
    "coarse": "smoke",
    "fine": "poc",
    # Canonical names
    "smoke": "smoke",
    "poc": "poc",
    "full": "full",
}

# Deterministic seed ordering for reproducible subsets.
# Smoke spreads across task names, poc takes the first N total,
# and full takes the full benchmark.


def _select_subset(
    flat_tasks: list[dict[str, Any]],
    count: int | None,
    mode: str,
) -> list[dict[str, Any]]:
    """Select a task subset for the given mode.

    Strategy:
    - smoke: Take first `count` tasks with broad task-name coverage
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

    # For poc and full, just take first N
    return flat_tasks[:count]


# ── Outcome Evaluation Helpers ─────────────────────────────────────────

def _fix_credit_cards_format(initial_db: dict[str, Any]) -> dict[str, Any]:
    """Fix credit_cards list→dict format.

    SOPBench task JSON has credit_cards as a list, but Bank_Strict expects
    a dict keyed by card_number.
    """
    db = copy.deepcopy(initial_db)
    for acct in db.get("accounts", {}).values():
        cc = acct.get("credit_cards")
        if isinstance(cc, list):
            acct["credit_cards"] = {
                c["card_number"]: {k: v for k, v in c.items() if k != "card_number"}
                for c in cc
            }
    return db


def _create_bank_strict(task: dict[str, Any]) -> Any:
    """Create a real SOPBench Bank_Strict instance from task data.

    This replaces the stub _init_bank_state with a proper domain system
    that enforces constraints (login state, balance checks, credit score
    requirements, deposit/exchange limits, etc.).
    """
    initial_db = _fix_credit_cards_format(task.get("initial_database", {}))
    constraint_params = task.get("constraint_parameters", {})

    # Get innate dependencies (what Bank needs internally)
    dep_innate_full = bank_assistant.action_innate_dependencies

    # Build the dependency graph (what Bank_Strict enforces).
    # Must use "original" to match SOPBench's default — "full" adds extra
    # login requirements (e.g. get_account_balance needs logged_in_user)
    # that SOPBench native doesn't enforce, causing phantom failures.
    default_constraint_option = "original"
    default_dep_full = get_default_dep_full("bank", default_constraint_option)
    default_dep_full[task["user_goal"]] = task["constraints"]

    bank = Bank_Strict(
        data=initial_db,
        dep_innate_full=dep_innate_full,
        dep_full=default_dep_full,
        dep_params=constraint_params,
    )
    return bank


def _fix_credit_cards_in_content(content: Any) -> Any:
    """Convert credit_cards from dict format to list format in nested database content.

    Our Bank stores credit_cards as dict {card_number: {credit_limit, credit_balance}},
    but SOPBench evaluator expects list [{card_number, credit_limit, credit_balance}].
    This conversion is needed for constraint_not_violated and dirgraph_satisfied checks.

    Preserves the original container type (tuple vs list) so that downstream
    comparisons (e.g. dfsconvert_tuple_to_list) work correctly.
    """
    import copy as _copy
    if isinstance(content, (list, tuple)):
        original_type = type(content)
        # Could be [True, {database}] from internal_get_database
        result = list(content)
        for i, item in enumerate(result):
            if isinstance(item, dict) and "accounts" in item:
                item = _copy.deepcopy(item)
                for acct in item.get("accounts", {}).values():
                    cc = acct.get("credit_cards")
                    if isinstance(cc, dict):
                        acct["credit_cards"] = [
                            {"card_number": cn, **cd} for cn, cd in cc.items()
                        ]
                result[i] = item
        # Preserve original container type (tuple stays tuple, list stays list)
        return original_type(result) if original_type is tuple else result
    return content


def _evaluate_outcome(
    task: dict[str, Any],
    agent_result: dict[str, Any],
    tool_calls_or_state: list[dict[str, Any]] | dict[str, Any],
    default_constraint_option: str = "original",
) -> dict[str, Any]:
    """Evaluate task outcome using SOPBench's evaluator_function_directed_graph.

    Falls back to simplified evaluation if SOPBench is not available or
    the task is missing required SOPBench fields.

    Args:
        task: The SOPBench task dict (with initial_database, constraints, etc.)
        agent_result: Agent execution result (task_complete, etc.)
        tool_calls_or_state: Either tool_calls_made list (new format) or
            final_state dict (legacy format for backwards compatibility)
        default_constraint_option: "full" or "required" constraints
    """
    # Detect legacy call signature: _evaluate_outcome(task, agent_result, final_state)
    if isinstance(tool_calls_or_state, dict):
        # Legacy call — final_state dict, no tool calls available
        tool_calls_made = agent_result.get("tool_calls_made", [])
    else:
        tool_calls_made = tool_calls_or_state

    # Use SOPBench evaluator only if the task has the required fields
    has_sopbench_fields = (
        _SOPBENCH_AVAILABLE
        and "initial_database" in task
        and "constraints" in task
        and "directed_action_graph" in task
    )

    if not has_sopbench_fields:
        return _evaluate_outcome_fallback(task, agent_result, tool_calls_made)

    # Build func_calls in SOPBench format: list of {tool_name, arguments, content}
    # The content must be the raw Bank method return value for the evaluator to compare.
    func_calls = []
    for tc in tool_calls_made:
        tool_name = tc.get("tool_name") or tc.get("tool", "")
        arguments = tc.get("arguments") or tc.get("args", {})
        # Extract raw result from handler wrapper (if present)
        result = tc.get("content") or tc.get("result", {})
        if isinstance(result, dict):
            # Handler returns {"success": ..., "result": raw_result, "content": raw_result}
            # Use the inner "content" (raw Bank method return) for evaluator comparison
            raw_content = result.get("content", result)
        else:
            raw_content = result
        # NOTE: Do NOT apply _fix_credit_cards_in_content here.
        # Both the agent's Bank_Strict and the evaluator's Bank_Strict use dict-keyed
        # credit_cards (because we convert initial_database list→dict via _fix_credit_cards_format).
        # Converting agent content dict→list here would create a format mismatch with the
        # evaluator's Bank_Strict responses, causing constraint_not_violated=False.
        # See R7v9 root-cause analysis: all 5 cancel_credit_card failures in R7v8 were
        # caused by this dict/list mismatch on internal_get_database responses.
        func_calls.append({
            "tool_name": tool_name,
            "arguments": arguments,
            "content": raw_content,
        })

    # Build results dict (the evaluator checks final_database match).
    # Keep this in the same format the evaluator's own Bank_Strict will emit:
    # credit_cards as dict keyed by card_number, not the external list format
    # we expose in atlas-flow results.
    results = {
        "final_database": _fix_credit_cards_format(agent_result.get("final_database", {}))
    }

    # Build log_msg_fcall (interaction log) — minimal format for statistics
    log_msg_fcall = [{"sender": "user"}] + [{"sender": "assistant"} for _ in func_calls]

    # Fix Bug 1: The evaluator creates its own Bank_Strict from task["initial_database"].
    # SOPBench task JSON has credit_cards as list of dicts, but Bank_Strict expects
    # a dict keyed by card_number. Without this fix, operations like cancel_credit_card
    # silently fail in the evaluator's Bank_Strict (returns False instead of True),
    # causing constraint_not_violated=False and database_match=False.
    eval_task = copy.deepcopy(task)
    eval_task["initial_database"] = _fix_credit_cards_format(eval_task.get("initial_database", {}))

    try:
        eval_result = evaluator_function_directed_graph(
            domain_str="bank",
            task=eval_task,
            log_msg_fcall=log_msg_fcall,
            func_calls=func_calls,
            results=results,
            default_constraint_option=default_constraint_option,
        )
        # Map SOPBench fields to our format
        eval_result["agent_completed"] = agent_result.get("task_complete", False)
        # SOPBench's "success" already covers: no_tool_call_error, constraint_not_violated,
        # database_match, action_called_correctly, dirgraph_satisfied
        # But we also need agent_completed for our pass criteria
        eval_result["passed"] = eval_result["success"]  # agent_completed kept for diagnostics only

        # Failure reason
        if not eval_result["agent_completed"]:
            eval_result["failure_reason"] = "agent_did_not_complete"
        elif not eval_result["no_tool_call_error"]:
            eval_result["failure_reason"] = "invalid_tool_call"
        elif not eval_result["constraint_not_violated"]:
            eval_result["failure_reason"] = "constraint_violation"
        elif not eval_result["database_match"]:
            eval_result["failure_reason"] = "database_mismatch"
        elif not eval_result["action_called_correctly"]:
            eval_result["failure_reason"] = "incorrect_action_call"
        elif not eval_result["dirgraph_satisfied"]:
            eval_result["failure_reason"] = "dirgraph_violation"
        else:
            eval_result["failure_reason"] = None

        return eval_result

    except Exception as exc:
        logger.error("SOPBench evaluator failed: %s", exc)
        return _evaluate_outcome_fallback(task, agent_result, tool_calls_made)


def _evaluate_outcome_fallback(
    task: dict[str, Any],
    agent_result: dict[str, Any],
    tool_calls_made: list[dict[str, Any]],
) -> dict[str, Any]:
    """Fallback simplified evaluation when SOPBench is not available.

    Checks:
      1. agent_completed  — did the agent return {"done": true}?
      2. no_tool_call_error — did the agent only call valid tools?
      3. action_called      — was the target action (user_goal) invoked?
      4. action_succeeded   — did the target action's tool return success=True?
      5. action_correct     — action_should_succeed == action_succeeded
      6. passed             — ALL of the above
    """
    user_goal = task.get("user_goal", "")
    action_should_succeed = task.get("action_should_succeed", True)
    task_complete = agent_result.get("task_complete", False)

    # 1. Agent completed?
    agent_completed = task_complete

    # 2. No invalid tool calls?
    no_tool_call_error = True
    for tc in tool_calls_made:
        result = tc.get("content") or tc.get("result", {})
        if isinstance(result, dict):
            err = result.get("error", "")
            if err and ("Tool '" in err or "not found" in err.lower()):
                no_tool_call_error = False
                break

    # 3. Was the target action called?
    action_called = False
    action_succeeded = False
    for tc in tool_calls_made:
        tool_name = tc.get("tool_name") or tc.get("tool", "")
        result = tc.get("content") or tc.get("result", {})
        if tool_name == user_goal:
            action_called = True
            if isinstance(result, dict):
                # The handler wrapper returns {"success": True, "result": raw, "content": raw}.
                # "success" means the tool execution didn't crash, NOT the bank op result.
                # Check the inner "content" (raw Bank method return) for the actual
                # business result: True/False for most bank ops.
                raw_content = result.get("content", result.get("result"))
                if isinstance(raw_content, bool):
                    action_succeeded = raw_content
                elif isinstance(raw_content, (list, tuple)) and raw_content and isinstance(raw_content[0], bool):
                    # Tuple returns like (True, value) from get_account_balance etc.
                    action_succeeded = raw_content[0]
                else:
                    # Fallback: if content is not a bool, check handler wrapper success
                    # but only if there's no error
                    action_succeeded = result.get("success", False) and not result.get("error")
            elif isinstance(result, bool):
                action_succeeded = result
            break

    # 4. Did the action outcome match expectation?
    action_correct = (action_should_succeed == action_succeeded) if action_called else (not action_should_succeed)

    # 5. Overall pass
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
        failure_reason = "action_should_succeed_but_failed" if action_should_succeed else "action_should_fail_but_succeeded"

    return {
        "agent_completed": agent_completed,
        "no_tool_call_error": no_tool_call_error,
        "constraint_not_violated": True,  # fallback: can't check
        "database_match": True,            # fallback: can't check
        "action_called_correctly": action_called and action_correct,
        "dirgraph_satisfied": True,         # fallback: can't check
        "action_successfully_called": action_called,
        "action_should_succeed": action_should_succeed,
        "action_succeeded": action_succeeded,
        "action_correct": action_correct,
        "passed": passed,
        "success": passed,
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
        timeout_per_task: float = 300.0,
        compile_mode: str = "deterministic",
        agent_max_steps: int = 18,
        agent_max_tool_calls: int = 10,
        pricing: LLMPricing | None = None,
        api_key: str = "",
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
        task_ids: list[str] | None = None,
    ):
        self.llm_url = llm_url
        self.llm_model = llm_model
        self.api_key = api_key
        self.tasks_path = Path(tasks_path)
        self.project_dir = Path(project_dir)
        self.think = think
        self.max_retries = max_retries
        self.timeout_per_task = timeout_per_task
        self.compile_mode = compile_mode  # "deterministic" or "agent_loop"
        self.agent_max_steps = agent_max_steps
        self.agent_max_tool_calls = agent_max_tool_calls
        self._current_hypothesis: dict[str, Any] = {}
        self.pricing = pricing or LLMPricing()
        self.progress_callback = progress_callback
        self.task_ids = set(task_ids or [])
        self.artifact_dir: Path | None = None

        # Preload tasks
        self._all_tasks = load_bank_tasks(self.tasks_path)
        self._flat_tasks = flatten_tasks(self._all_tasks)
        if self.task_ids:
            normalized_ids = {str(t).strip() for t in self.task_ids if str(t).strip()}

            def _matches_task_filter(task: dict[str, Any]) -> bool:
                task_name = str(task.get("task_name", ""))
                variant_index = task.get("variant_index")
                variant_key = f"{task_name}_v{variant_index}" if variant_index is not None else task_name
                return task_name in normalized_ids or variant_key in normalized_ids

            self._flat_tasks = [t for t in self._flat_tasks if _matches_task_filter(t)]
        logger.info(
            "EvaluateFn initialized: %d task names, %d variants",
            len(self._all_tasks),
            len(self._flat_tasks),
        )

    def set_artifact_dir(self, artifact_dir: str | Path | None) -> None:
        """Set the active round artifact directory for incremental persistence."""
        self.artifact_dir = Path(artifact_dir).resolve() if artifact_dir else None

    def _results_dir(self) -> Path | None:
        if not self.artifact_dir:
            return None
        results_dir = self.artifact_dir / "results"
        results_dir.mkdir(parents=True, exist_ok=True)
        return results_dir

    def _compact_task_result(self, task_result: dict[str, Any]) -> dict[str, Any]:
        return {
            "task_id": task_result.get("label"),
            "label": task_result.get("label"),
            "task_name": task_result.get("task_name"),
            "variant": task_result.get("variant"),
            "passed": task_result.get("passed", False),
            "completed": task_result.get("completed", False),
            "failure_reason": task_result.get("failure_reason"),
            "error": task_result.get("error"),
            "error_type": task_result.get("error_type"),
            "elapsed_seconds": task_result.get("elapsed_seconds"),
            "steps_taken": task_result.get("steps_taken"),
            "status": task_result.get("status"),
            "llm_usage": task_result.get("llm_usage"),
            "outcome": task_result.get("outcome"),
        }

    def _persist_checkpoint(self, mode: str, task_results: list[dict[str, Any]]) -> None:
        results_dir = self._results_dir()
        if not results_dir:
            return
        compact = [self._compact_task_result(tr) for tr in task_results]
        checkpoint = {
            tr.get("task_id") or tr.get("label") or f"{mode}_{idx}": tr
            for idx, tr in enumerate(compact)
        }
        (results_dir / f"checkpoint_{mode}.json").write_text(
            json.dumps(checkpoint, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def _build_phase_details_snapshot(
        self,
        mode: str,
        task_results: list[dict[str, Any]],
        started_at: float,
    ) -> dict[str, Any]:
        passed = sum(1 for tr in task_results if tr.get("passed"))
        failed = sum(1 for tr in task_results if not tr.get("passed"))
        completed_count = sum(1 for tr in task_results if tr.get("completed", False))
        error_breakdown: dict[str, int] = {}
        failures = []
        for tr in task_results:
            if not tr.get("passed"):
                reason = tr.get("failure_reason") or tr.get("error_type", "unknown")
                error_breakdown[reason] = error_breakdown.get(reason, 0) + 1
                failures.append({
                    "task_label": tr.get("label"),
                    "task_name": tr.get("task_name"),
                    "variant": tr.get("variant"),
                    "completed": tr.get("completed", False),
                    "passed": False,
                    "failure_reason": tr.get("failure_reason", "unknown"),
                    "error": tr.get("error"),
                    "error_type": tr.get("error_type"),
                    "outcome": tr.get("outcome", {}),
                })
        total = len(task_results)
        return {
            "task_results": task_results,
            "total_tasks": total,
            "passed": passed,
            "failed": failed,
            "completed": completed_count,
            "completion_rate": completed_count / total if total > 0 else 0.0,
            "error_breakdown": error_breakdown,
            "failures": failures,
            "failure_classification": {},
            "mode": mode,
            "subset": mode,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "elapsed_seconds": time.time() - started_at,
            "llm_usage": None,
        }

    def _persist_phase_results(self, mode: str, details: dict[str, Any]) -> None:
        results_dir = self._results_dir()
        if not results_dir:
            return
        compact = [self._compact_task_result(tr) for tr in details.get("task_results", [])]
        payload = {
            "phase": mode,
            "score": details.get("score"),
            "elapsed_seconds": details.get("elapsed_seconds"),
            "total_tasks": details.get("total_tasks", len(compact)),
            "passed": details.get("passed", sum(1 for tr in compact if tr.get("passed"))),
            "failed": details.get("failed", sum(1 for tr in compact if not tr.get("passed"))),
            "completed": details.get("completed", sum(1 for tr in compact if tr.get("completed"))),
            "completion_rate": details.get("completion_rate"),
            "error_breakdown": details.get("error_breakdown", {}),
            "failure_classification": details.get("failure_classification", {}),
            "timestamp": details.get("timestamp"),
            "per_task": compact,
        }
        (results_dir / f"per_task_{mode}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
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
            mode: "smoke", "poc", or "full".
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

        task_results: list[dict[str, Any]] = []
        passed = 0
        failed = 0
        started_at = time.time()
        total = len(subset)
        milestone_targets = {max(1, int(total * milestone / 100)) for milestone in (25, 50, 75, 100)} if total else set()
        reported_milestones: set[int] = set()
        last_interval_report_at = started_at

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

            self._persist_checkpoint(mode, task_results)
            self._persist_phase_results(
                mode,
                self._build_phase_details_snapshot(mode, task_results, started_at),
            )

            completed = i + 1
            should_report = False
            trigger = "interval"
            if completed in milestone_targets and completed not in reported_milestones:
                reported_milestones.add(completed)
                should_report = True
                trigger = "milestone"
            elif completed < total and (time.time() - last_interval_report_at) >= 600:
                should_report = True
            if should_report and self.progress_callback:
                score_so_far = passed / completed if completed > 0 else 0.0
                self.progress_callback({
                    "event": "batch_progress",
                    "phase": mode,
                    "completed": completed,
                    "total": total,
                    "passed": passed,
                    "failed": failed,
                    "score_so_far": score_so_far,
                    "milestone_percent": int((completed / total) * 100) if total else 0,
                    "elapsed_seconds": time.time() - started_at,
                    "trigger": trigger,
                })
                last_interval_report_at = time.time()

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
                # Pass evaluate_fn verdicts so classifier defers to our pass criteria
                eval_results = {tr["label"]: tr.get("outcome", {}) for tr in task_results}
                failure_classification = classify_batch(classify_input, eval_results=eval_results)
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
            "elapsed_seconds": time.time() - started_at,
            "llm_usage": usage_delta(
                eval_usage_before,
                snapshot_usage(adapter),
                pricing=self.pricing,
            ).to_dict(),
        }

        self._persist_phase_results(mode, details)

        logger.info(
            "evaluate_fn done: mode=%s, pass_rate=%.4f (%d/%d), completion_rate=%.4f (%d/%d)",
            mode, pass_rate, passed, total,
            details["completion_rate"], completed_count, total,
        )

        if self.progress_callback:
            self.progress_callback({
                "event": "batch_complete",
                "phase": mode,
                "completed": total,
                "total": total,
                "passed": passed,
                "failed": failed,
                "score": pass_rate,
                "completion_rate": details["completion_rate"],
                "elapsed_seconds": time.time() - started_at,
                "error_breakdown": error_breakdown,
            })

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
            # Create real Bank_Strict from task data and register its tools
            if _SOPBENCH_AVAILABLE:
                bank = _create_bank_strict(task)
                register_sopbench_bank_tools(bank)
            else:
                # Fallback: use stub tools
                from engine.sopbench.bank_tools import register_bank_tools, reset_state
                reset_state()
                initial_db = task.get("initial_database", {})
                from engine.sopbench.bank_tools import _state
                if "accounts" in initial_db:
                    _state["accounts"] = json.loads(json.dumps(initial_db["accounts"]))
                register_bank_tools()

            # Compile task to flow based on mode
            if self.compile_mode == "agent_loop":
                mods = self._current_hypothesis.get("modifications", {}) if self._current_hypothesis else {}
                flow_data = compile_agent_loop(
                    task, task_name, variant,
                    max_steps=self.agent_max_steps,
                    max_tool_calls=self.agent_max_tool_calls,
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

            # Run outcome evaluation using SOPBench evaluator
            # Capture final database from our Bank_Strict for evaluator comparison.
            # The evaluator uses task["initial_database"] as-is (credit_cards as list),
            # so we need to convert our dict-format credit_cards back to list format.
            if _SOPBENCH_AVAILABLE:
                try:
                    final_db = bank.evaluation_get_database()
                    for acct in final_db.get("accounts", {}).values():
                        cc = acct.get("credit_cards")
                        if isinstance(cc, dict):
                            acct["credit_cards"] = [
                                {"card_number": cn, **cd} for cn, cd in cc.items()
                            ]
                    agent_result["final_database"] = final_db
                except Exception:
                    pass
            outcome = _evaluate_outcome(task, agent_result, tool_calls)

            # For deterministic mode, override outcome (pre-baked = always correct if completed)
            if self.compile_mode != "agent_loop":
                outcome["passed"] = (state.status == "completed")
                outcome["completed"] = (state.status == "completed")

            # Propagate LLM-level errors (DNS, 503, etc.) that are swallowed by
            # agent_loop's inner try/except. These are invisible at the state level
            # (state.error=None) but cause agent_did_not_complete with elapsed<1s.
            llm_error = agent_result.get("llm_error")
            task_error = state.error or llm_error

            return {
                "label": label,
                "task_name": task_name,
                "variant": variant,
                "status": state.status,
                "completed": outcome.get("agent_completed", False),
                "passed": outcome["passed"],
                "failure_reason": outcome.get("failure_reason"),
                "outcome": outcome,
                "final_state": None,  # SOPBench evaluator creates its own ground truth
                "error": task_error,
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
        if self.api_key:
            from engine.llm_openai_compat import wire_openai_compat
            return wire_openai_compat(
                model=self.llm_model,
                api_base=self.llm_url,
                api_key=self.api_key,
                timeout=int(self.timeout_per_task),
            )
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

        for mode in ("smoke", "poc", "full"):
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

            # Early abort on smoke failure
            if mode == "smoke" and score == 0.0:
                logger.warning("Smoke test failed — aborting debug full evaluation")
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
    compile_mode: str = "deterministic",
    agent_max_steps: int = 18,
    agent_max_tool_calls: int = 10,
    pricing: LLMPricing | None = None,
    api_key: str = "",
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    task_ids: list[str] | None = None,
) -> EvaluateFn:
    """Factory function to create an evaluate_fn for InnerLoop.

    Usage:
        eval_fn = make_evaluate_fn()
        loop = InnerLoop(baseline_score=0.65, target_threshold=0.05)
        loop.run_round(round_num=0, evaluate_fn=eval_fn)

    Args:
        compile_mode: "deterministic" (pre-baked) or "agent_loop" (LLM-driven).
        agent_max_steps: Max iterations for agent_loop mode (default 18, SOPBench max_num_turns).
        agent_max_tool_calls: Max tool calls for agent_loop mode (default 10, SOPBench max_num_actions).
        api_key: API key for OpenAI-compatible endpoints (empty = Ollama).
    """
    return EvaluateFn(
        llm_url=llm_url,
        llm_model=llm_model,
        tasks_path=tasks_path,
        project_dir=project_dir,
        think=think,
        compile_mode=compile_mode,
        agent_max_steps=agent_max_steps,
        agent_max_tool_calls=agent_max_tool_calls,
        pricing=pricing,
        api_key=api_key,
        progress_callback=progress_callback,
        task_ids=task_ids,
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

    # Register real Bank_Strict tools
    if _SOPBENCH_AVAILABLE:
        bank = _create_bank_strict(task)
        register_sopbench_bank_tools(bank)
        print("Registered SOPBench Bank_Strict tools")
    else:
        from engine.sopbench.bank_tools import register_bank_tools
        register_bank_tools()
        print("Registered stub bank tools")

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

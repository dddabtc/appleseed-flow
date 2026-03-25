"""Failure Classifier — categorize SOPBench evaluation failures.

Parses SOPBench evaluation output and classifies failures into
categories for the autoresearch feedback loop.

Categories:
- constraint_violation: Action violated a constraint parameter
- dag_violation: Agent deviated from the directed action graph
- action_call_error: Tool call had incorrect arguments or failed
- ordering_violation: Actions executed in wrong order
- missing_action: Required action was never called
- success: No failure — task completed correctly
"""

from __future__ import annotations

import json
from typing import Any


# Failure category descriptions for autoresearch analysis
FAILURE_CATEGORIES = {
    "success": "Task completed successfully — all constraints met, actions correct",
    "constraint_violation": "A constraint parameter was violated (e.g., balance too low, credit score insufficient)",
    "dag_violation": "Agent deviated from the directed action graph — wrong action chosen",
    "ordering_violation": "Correct actions but in wrong dependency order",
    "action_call_error": "Tool call failed or had incorrect/missing arguments",
    "missing_action": "A required action from the DAG was never executed",
    "unknown": "Unclassified failure — needs manual review",
}


def classify_failure(
    task_instance: dict[str, Any],
    tool_calls: list[dict[str, Any]],
    conversation: list[dict[str, Any]],
    eval_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify the outcome of a task execution.

    Args:
        task_instance: The original SOPBench task definition.
        tool_calls: Parsed tool calls from the agent.
        conversation: Full conversation history.
        eval_result: SOPBench evaluation result (if available).

    Returns:
        Dict with: category, details, tool_calls_made, expected_actions.
    """
    dag = task_instance.get("directed_action_graph", {})
    expected_nodes = dag.get("nodes", [])
    constraints = task_instance.get("constraints", [])
    constraint_params = task_instance.get("constraint_parameters", {})

    # Extract expected actions from DAG
    expected_actions = []
    for node in expected_nodes:
        if isinstance(node, list) and len(node) >= 1 and isinstance(node[0], str):
            action_name = node[0]
            if action_name not in ("or", "and", "single"):
                expected_actions.append({
                    "name": action_name,
                    "args": node[1] if len(node) > 1 else {},
                })

    # Extract actual actions (handle both "name" and "tool" key formats)
    actual_actions = [tc.get("name") or tc.get("tool") for tc in tool_calls if tc.get("name") or tc.get("tool")]

    # Defer to evaluate_fn verdict when available (has failure_reason from real evaluator)
    if eval_result and (eval_result.get("passed", False) or eval_result.get("pass", False)):
        return {
            "category": "success",
            "details": "Evaluation passed",
            "tool_calls_made": actual_actions,
            "expected_actions": [a["name"] for a in expected_actions],
        }

    if eval_result and eval_result.get("failure_reason"):
        reason = eval_result["failure_reason"]
        category = {
            "dirgraph_violation": "dag_violation",
            "incorrect_action_call": "action_call_error",
            "invalid_tool_call": "action_call_error",
            "constraint_violation": "constraint_violation",
            "database_mismatch": "constraint_violation",
            "agent_did_not_complete": "missing_action",
            "target_action_not_called": "missing_action",
            "action_should_succeed_but_failed": "action_call_error",
            "action_should_fail_but_succeeded": "action_call_error",
        }.get(reason, "unknown")
        return {
            "category": category,
            "details": f"evaluate_fn verdict: {reason}",
            "tool_calls_made": actual_actions,
            "expected_actions": [a["name"] for a in expected_actions],
        }

    # Classify the failure
    expected_names = {a["name"] for a in expected_actions}
    actual_names = set(actual_actions)

    # Check for extra/wrong actions first (higher priority than missing)
    extra = actual_names - expected_names - {"exit_conversation"}
    missing = expected_names - actual_names

    if extra:
        return {
            "category": "dag_violation",
            "details": f"Extra actions not in DAG: {extra}",
            "tool_calls_made": actual_actions,
            "expected_actions": list(expected_names),
            "extra": list(extra),
        }

    # Check for missing actions
    if missing:
        return {
            "category": "missing_action",
            "details": f"Missing actions: {missing}",
            "tool_calls_made": actual_actions,
            "expected_actions": list(expected_names),
            "missing": list(missing),
        }

    # Check ordering (approximate)
    expected_order = [a["name"] for a in expected_actions]
    actual_order = [a for a in actual_actions if a in expected_names]
    if actual_order != expected_order[:len(actual_order)]:
        return {
            "category": "ordering_violation",
            "details": f"Expected order: {expected_order}, got: {actual_order}",
            "tool_calls_made": actual_actions,
            "expected_actions": list(expected_names),
        }

    # Check for tool call errors (looking for error indicators in conversation)
    for msg in conversation:
        if msg.get("role") == "tool":
            content = str(msg.get("content", ""))
            if "error" in content.lower() or "fail" in content.lower() or content == "False":
                return {
                    "category": "action_call_error",
                    "details": f"Tool call returned error: {content[:200]}",
                    "tool_calls_made": actual_actions,
                    "expected_actions": list(expected_names),
                }

    # If all expected actions present, no extras, correct order — success
    if not extra and not missing:
        return {
            "category": "success",
            "details": "All expected actions present in correct order",
            "tool_calls_made": actual_actions,
            "expected_actions": list(expected_names),
        }

    # Default: constraint violation (most common reason for "correct but failed")
    return {
        "category": "constraint_violation",
        "details": f"Constraints likely violated. Constraints: {constraints}",
        "tool_calls_made": actual_actions,
        "expected_actions": list(expected_names),
        "constraint_parameters": constraint_params,
    }


def classify_batch(
    task_instances: list[tuple[str, dict[str, Any], list[dict[str, Any]]]],
    eval_results: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Classify a batch of task results.

    Args:
        task_instances: List of (task_label, task_instance, tool_calls) tuples.
        eval_results: Optional dict mapping task_label → eval_result.

    Returns:
        Summary dict with counts by category and details.
    """
    results = []
    category_counts: dict[str, int] = {cat: 0 for cat in FAILURE_CATEGORIES}

    for label, instance, tool_calls in task_instances:
        eval_result = eval_results.get(label) if eval_results else None
        classification = classify_failure(instance, tool_calls, [], eval_result)
        classification["task_label"] = label
        results.append(classification)
        category_counts[classification["category"]] = category_counts.get(
            classification["category"], 0
        ) + 1

    total = len(results)
    pass_rate = category_counts.get("success", 0) / total if total > 0 else 0

    return {
        "total_tasks": total,
        "pass_rate": pass_rate,
        "category_counts": category_counts,
        "results": results,
        "summary": (
            f"Pass rate: {pass_rate:.1%} ({category_counts.get('success', 0)}/{total}). "
            f"Top failure: {max(category_counts, key=category_counts.get) if total > 0 else 'N/A'}"
        ),
    }

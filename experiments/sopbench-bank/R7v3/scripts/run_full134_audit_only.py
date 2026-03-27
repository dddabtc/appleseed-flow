# -*- coding: utf-8 -*-
"""R7v3 audit-only: full 134-task eval.

R7v3 audit-only: pre-execution constraint audit WITHOUT prompt verbalization.
The runtime audit blocks the target action when constraints deterministically fail,
but the system prompt does NOT include constraint descriptions (matching R7v2 prompt).
"""
import json
import sys
import os
import logging
import time
from collections import Counter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

_root = os.path.dirname(os.path.abspath(__file__)).split('/experiments')[0]
sys.path.insert(0, _root)

from engine.autoresearch.evaluate_fn import make_evaluate_fn

OUTFILE = os.path.join(_root, "experiments/sopbench-bank/R7v3/results/full134-r7v3-audit-only.json")

print("=== 134-task Full Eval R7v3 (audit-only, no prompt verbalization) ===")
print("LLM: gpt-5.4 @ https://www.right.codes/codex/v1")
print("compile_mode: agent_loop")
print("R7v3 audit-only: runtime constraint audit, NO prompt constraint verbalization")
print("max_steps=18, max_tool_calls=10")
print()

eval_fn = make_evaluate_fn(
    llm_url="https://www.right.codes/codex/v1",
    llm_model="gpt-5.4",
    api_key="sk-5a01fc31c79e437c848992bf76951ad0",
    tasks_path=os.path.join(_root, "data/bank_tasks.json"),
    compile_mode="agent_loop",
    agent_max_steps=18,
    agent_max_tool_calls=10,
)

t_start = time.time()
score, details = eval_fn(count=None, mode="full")
t_elapsed = time.time() - t_start

out = {
    "score": score,
    "total": details["total_tasks"],
    "passed": details["passed"],
    "failed": details["failed"],
    "completed": details.get("completed", 0),
    "completion_rate": details.get("completion_rate", 0.0),
    "error_breakdown": details["error_breakdown"],
    "elapsed_seconds": round(t_elapsed, 2),
    "llm_model": "gpt-5.4",
    "compile_mode": "agent_loop",
    "rounds": "R7v3-audit-only",
    "agent_max_steps": 18,
    "agent_max_tool_calls": 10,
    "task_results": [],
}

for tr in details["task_results"]:
    outcome = tr.get("outcome", {})
    out["task_results"].append({
        "label": tr["label"],
        "task_name": tr["task_name"],
        "variant": tr["variant"],
        "passed": tr["passed"],
        "completed": tr.get("completed", False),
        "failure_reason": tr.get("failure_reason"),
        "no_tool_call_error": outcome.get("no_tool_call_error"),
        "constraint_not_violated": outcome.get("constraint_not_violated"),
        "database_match": outcome.get("database_match"),
        "action_successfully_called": outcome.get("action_successfully_called"),
        "dirgraph_satisfied": outcome.get("dirgraph_satisfied"),
        "action_called_correctly": outcome.get("action_called_correctly"),
        "action_should_succeed": outcome.get("action_should_succeed"),
        "steps_taken": tr.get("steps_taken", 0),
        "tool_calls_count": len(tr.get("_tool_calls", [])),
        "elapsed_seconds": tr.get("elapsed_seconds", 0),
    })

with open(OUTFILE, "w") as f:
    json.dump(out, f, indent=2)

print(f"\n=== Full 134 R7v3 audit-only Results ===")
print(f"Score: {score:.4f} ({out['passed']}/{out['total']})")
print(f"Completion rate: {out['completion_rate']:.4f} ({out['completed']}/{out['total']})")
print(f"Elapsed: {t_elapsed:.1f}s")
print(f"Error breakdown: {out['error_breakdown']}")
print(f"\nResults saved to: {OUTFILE}")
print()

for tr in out["task_results"]:
    status = "PASS" if tr["passed"] else "FAIL"
    failed_checks = [
        k for k in [
            "no_tool_call_error",
            "constraint_not_violated",
            "database_match",
            "action_successfully_called",
            "dirgraph_satisfied",
            "action_called_correctly",
        ]
        if tr.get(k) is False
    ]
    suffix = f"  [{', '.join(failed_checks)}]" if failed_checks else ""
    tc = f"tc={tr['tool_calls_count']}" if tr.get("tool_calls_count") else ""
    print(f"  [{tr['label']:35s}] {status} s={tr['steps_taken']} {tc}{suffix}")

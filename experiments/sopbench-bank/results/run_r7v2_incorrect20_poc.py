# -*- coding: utf-8 -*-
"""Run R7v2 on 20 R6 incorrect_action_call tasks.

Subset is built from the first 20 R6 incorrect_action_call failures.
R7v2 moves constraint gating to early-done handling and keeps tool execution
natural, while using tri-state auth/login tracking for deterministic negatives.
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

TASKS_PATH = os.path.join(_root, "experiments/sopbench-bank/results/r6_incorrect20_tasks.json")
OUTFILE = os.path.join(_root, "experiments/sopbench-bank/results/r7v2-incorrect20-poc.json")

print("=== 20-task R7v2 POC on R6 incorrect_action_call subset ===")
print("LLM: gpt-5.4 @ https://www.right.codes/codex/v1")
print("compile_mode: agent_loop")
print(f"Tasks file: {TASKS_PATH}")
print("Subset: first 20 R6 incorrect_action_call tasks")
print("R7v2: early-done constraint gating + tri-state auth/login tracking")
print("max_steps=18, max_tool_calls=10")
print()

eval_fn = make_evaluate_fn(
    llm_url="https://www.right.codes/codex/v1",
    llm_model="gpt-5.4",
    api_key="sk-5a01fc31c79e437c848992bf76951ad0",
    tasks_path=TASKS_PATH,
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
    "rounds": "R7v2-poc-incorrect20",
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

print("\n=== R7v2 POC Results (20 R6 incorrect_action_call tasks) ===")
print(f"Score: {score:.4f} ({out['passed']}/{out['total']})")
print(f"Completion rate: {out['completion_rate']:.4f} ({out['completed']}/{out['total']})")
print(f"Elapsed: {t_elapsed:.1f}s")
print(f"Error breakdown: {out['error_breakdown']}")
print(f"\nResults saved to: {OUTFILE}")
print()

tc_dist = Counter()
for tr in out["task_results"]:
    tc_dist[tr["tool_calls_count"]] += 1
print("Tool calls distribution:")
for n in sorted(tc_dist.keys()):
    print(f"  {n} calls: {tc_dist[n]} tasks")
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

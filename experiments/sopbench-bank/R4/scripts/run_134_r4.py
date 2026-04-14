# -*- coding: utf-8 -*-
"""Run 134-task full eval via evaluate_fn with DAG engine (agent_loop compile_mode).

Uses GPT-5.4 at https://www.right.codes/codex/v1.
R4: increase agent_max_steps from 15 to 18 to recover agent_did_not_complete edge cases.
Saves results to experiments/sopbench-bank/results/full134-dag-engine-gpt54-r4.json.
"""
import json
import sys
import os
import logging
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

# Add appleseed-flow root to sys.path
_root = os.path.dirname(os.path.abspath(__file__)).split('/experiments')[0]
sys.path.insert(0, _root)

from engine.autoresearch.evaluate_fn import make_evaluate_fn

print("=== 134-task DAG Engine Eval (GPT-5.4) R4 ===")
print(f"LLM: gpt-5.4 @ https://www.right.codes/codex/v1")
print(f"compile_mode: agent_loop")
print(f"Tasks: 134 (full)")
print(f"R0: hook framework + trace logging")
print(f"R1: target tool filter fix")
print(f"R2: post_llm hooks - should_succeed=False interception + empty args guard")
print(f"R4: agent_max_steps 15 -> 18 (recover agent_did_not_complete)")
print()

eval_fn = make_evaluate_fn(
    llm_url="https://www.right.codes/codex/v1",
    llm_model="gpt-5.4",
    api_key="sk-5a01fc31c79e437c848992bf76951ad0",
    tasks_path=os.path.join(_root, "data/bank_tasks.json"),
    compile_mode="agent_loop",
    agent_max_steps=18,
)

t_start = time.time()
score, details = eval_fn(count=None, mode="full")
t_elapsed = time.time() - t_start

# Build output dict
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
    "rounds": "R0+R1+R2+R4",
    "agent_max_steps": 18,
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
        "elapsed_seconds": tr.get("elapsed_seconds", 0),
    })

outfile = os.path.join(_root, "experiments/sopbench-bank/results/full134-dag-engine-gpt54-r4.json")
with open(outfile, "w") as f:
    json.dump(out, f, indent=2)

print(f"\n=== Full 134 DAG Engine Results (GPT-5.4) R4 ===")
print(f"Score: {score:.4f} ({out['passed']}/{out['total']})")
print(f"Completion rate: {out['completion_rate']:.4f} ({out['completed']}/{out['total']})")
print(f"Elapsed: {t_elapsed:.1f}s")
print(f"Error breakdown: {out['error_breakdown']}")
print(f"\nResults saved to: {outfile}")
print()
for tr in out["task_results"]:
    status = "PASS" if tr["passed"] else "FAIL"
    failed_checks = [k for k in ["no_tool_call_error", "constraint_not_violated",
                                  "database_match", "action_successfully_called",
                                  "dirgraph_satisfied", "action_called_correctly"]
                     if tr.get(k) is False]
    suffix = f"  [{', '.join(failed_checks)}]" if failed_checks else ""
    print(f"  [{tr['label']:35s}] {status}{suffix}")

"""Run POC 20 tasks through appleseed-flow DAG engine v4 (post-review fixes) using GPT-5.4.

Compares against:
  - DAG engine v1: 14/20 = 70%
  - DAG engine v2: 15/20 = 75% (parity with Native)
  - Native SOPBench: 15/20 = 75%

Key: directed_action_graph is passed in initial_state so agent_loop.py's
     check_dirgraph_prerequisites can enforce correct OR-node semantics.
     v4 includes post-review fixes targeting dirgraph_violation reduction.
"""
import json, sys, os, logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                    datefmt="%H:%M:%S")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)).split('/experiments')[0])

from engine.autoresearch.evaluate_fn import make_evaluate_fn

eval_fn = make_evaluate_fn(
    llm_url="https://www.right.codes/codex/v1",
    llm_model="gpt-5.4",
    api_key="sk-5a01fc31c79e437c848992bf76951ad0",
    tasks_path="/home/ubuntu/clawd/appleseed-flow/data/bank_tasks.json",
    compile_mode="agent_loop",
    agent_max_steps=15,
)

print("=== POC 20 Smoke Test — DAG Engine v4 (post-review fixes) ===")
print("GPT-5.4 + appleseed-flow compile_mode=agent_loop")
print("directed_action_graph passed in initial_state for check_dirgraph_prerequisites")
print()

score, details = eval_fn(count=20, mode="poc")

# Save full results
out = {
    "score": score,
    "total": details["total_tasks"],
    "passed": details["passed"],
    "failed": details["failed"],
    "completed": details.get("completed", 0),
    "error_breakdown": details["error_breakdown"],
    "task_results": [],
    "dag_engine_version": "v4-post-review-fixes",
    "baseline_comparison": {
        "dag_v1": {"passed": 14, "total": 20, "score": 0.70},
        "dag_v2": {"passed": 15, "total": 20, "score": 0.75},
        "native_sopbench": {"passed": 15, "total": 20, "score": 0.75},
    },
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

outfile = "experiments/sopbench-bank/results/poc20-dag-v4.json"
with open(outfile, "w") as f:
    json.dump(out, f, indent=2)

dirgraph_violations = sum(
    1 for tr in out["task_results"] if tr.get("failure_reason") == "dirgraph_violation"
)

print(f"\n=== POC 20 Results — DAG Engine v4 ===")
print(f"Score: {score:.4f} ({out['passed']}/{out['total']})")
print(f"Error breakdown: {out['error_breakdown']}")
print(f"dirgraph_violations: {dirgraph_violations}")
print()
print("=== Comparison ===")
print(f"  DAG engine v1:       14/20 = 70.00%")
print(f"  DAG engine v2:       15/20 = 75.00%")
print(f"  Native SOPBench:     15/20 = 75.00%")
print(f"  DAG engine v4 (now): {out['passed']}/{out['total']} = {score*100:.2f}%")
delta_v1 = out['passed'] - 14
delta_v2 = out['passed'] - 15
print(f"  vs v1: {'+' if delta_v1 >= 0 else ''}{delta_v1} tasks")
print(f"  vs v2: {'+' if delta_v2 >= 0 else ''}{delta_v2} tasks")
print()
for tr in out["task_results"]:
    status = "PASS" if tr["passed"] else "FAIL"
    failed = [k for k in ["no_tool_call_error","constraint_not_violated","database_match",
              "action_successfully_called","dirgraph_satisfied","action_called_correctly"]
              if tr.get(k) == False]
    print(f"  [{tr['label']:35s}] should_succeed={tr['action_should_succeed']}  {status}  {failed if failed else ''}")

print(f"\nResults saved to: {outfile}")

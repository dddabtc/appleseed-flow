"""Run all 134 SOPBench bank task variants using AGENT LOOP (LLM) and check Bank_Strict success."""
import json, sys, time, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)).split('/experiments')[0])

from engine.sopbench import load_bank_tasks, compile_agent_loop, register_bank_tools, flatten_tasks
from engine.llm_ollama import wire_ollama
from engine.runner import FlowRunner

LLM_URL = "http://192.168.1.136:11434"
LLM_MODEL = "ollama/qwen3.5:9b"
MAX_STEPS = 15
RESULTS_FILE = "experiments/sopbench-bank/results/agent-eval-no-constraint-desc.json"

tasks = load_bank_tasks("data/bank_tasks.json")
flat = flatten_tasks(tasks)
register_bank_tools()
adapter = wire_ollama(model=LLM_MODEL, api_base=LLM_URL, think=False)

results = []
t0 = time.time()

for i, task in enumerate(flat):
    task_name = task["task_name"]
    variant = task["variant_index"]
    flow_data = compile_agent_loop(task, task_name, variant, max_steps=MAX_STEPS)

    runner = FlowRunner(db_path=":memory:")
    adapter.reset_usage()
    try:
        state = runner.run(flow_data=flow_data, inputs={})
        success = state.data.get("success", None)
        gate = state.data.get("gate_passed", None)
        passed = (success is True) or (gate is True)
        status = "pass" if passed else "fail"
        error = state.error or ""
        msg = state.data.get("message", "")
        usage = adapter.snapshot_usage()
    except Exception as e:
        status = "error"
        error = str(e)
        msg = ""
        success = None
        gate = None
        usage = {"calls": 0, "total_tokens": 0}
    finally:
        runner.close()

    results.append({
        "task": task_name, "variant": variant, "status": status,
        "success": success, "gate_passed": gate, "error": error, "message": msg,
        "llm_calls": usage.get("calls", 0), "tokens": usage.get("total_tokens", 0)
    })

    elapsed = time.time() - t0
    done = i + 1
    rate = done / elapsed * 60 if elapsed > 0 else 0
    print(f"[{done:3d}/134] {task_name} v{variant}: {status}  "
          f"(calls={usage.get('calls',0)}, {elapsed:.0f}s, {rate:.1f}/min)", flush=True)

    # Save intermediate results every 10 tasks
    if done % 10 == 0 or done == len(flat):
        with open(RESULTS_FILE, "w") as f:
            json.dump({"results": results, "summary": {
                "total": len(results),
                "pass": sum(1 for r in results if r["status"] == "pass"),
                "fail": sum(1 for r in results if r["status"] == "fail"),
                "error": sum(1 for r in results if r["status"] == "error"),
                "elapsed_sec": elapsed
            }}, f, indent=2)

total_time = time.time() - t0
pass_count = sum(1 for r in results if r["status"] == "pass")
fail_count = sum(1 for r in results if r["status"] == "fail")
error_count = sum(1 for r in results if r["status"] == "error")

print(f"\n=== FINAL: {pass_count}/134 passed ({pass_count/134*100:.2f}%) ===")
print(f"  Fail: {fail_count}, Error: {error_count}, Time: {total_time:.0f}s")

# Failure breakdown by task
from collections import Counter
fail_tasks = Counter(r["task"] for r in results if r["status"] != "pass")
print("\nFailures by task:")
for task, count in fail_tasks.most_common():
    print(f"  {task}: {count}")

# Failure details
print("\nFailure details:")
for r in results:
    if r["status"] != "pass":
        print(f"  {r['task']} v{r['variant']}: {r['status']} - {r['error'] or r['message']}")

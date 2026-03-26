"""Run all 134 SOPBench bank task variants and check Bank_Strict success."""
import json, sys, time, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)).split('/experiments')[0])

from engine.sopbench import load_bank_tasks, compile_task_to_flow, register_bank_tools, flatten_tasks
from engine.llm_ollama import wire_ollama
from engine.runner import FlowRunner

tasks = load_bank_tasks("data/bank_tasks.json")
flat = flatten_tasks(tasks)
register_bank_tools()
wire_ollama(model="ollama/qwen3.5:9b", api_base="http://192.168.1.136:11434", think=False)

results = []
t0 = time.time()

for i, task in enumerate(flat):
    task_name = task["task_name"]
    variant = task["variant_index"]
    flow_data = compile_task_to_flow(task, task_name, variant)
    runner = FlowRunner(db_path=":memory:")
    try:
        state = runner.run(flow_data=flow_data, inputs={})
        success = state.data.get("success", None)
        gate = state.data.get("gate_passed", None)
        passed = (success is True) or (gate is True)
        status = "pass" if passed else "fail"
        error = state.error or ""
        msg = state.data.get("message", "")
    except Exception as e:
        status = "error"
        error = str(e)
        msg = ""
        success = None
        gate = None
    finally:
        runner.close()
    
    results.append({
        "task": task_name, "variant": variant, "status": status,
        "success": success, "gate_passed": gate, "error": error, "message": msg
    })
    
    elapsed = time.time() - t0
    done = i + 1
    rate = done / elapsed * 60  # tasks per minute
    print(f"[{done:3d}/134] {task_name} v{variant}: {status}  ({elapsed:.0f}s, {rate:.1f} tasks/min)", flush=True)
    
    # Save intermediate results every 10 tasks
    if done % 10 == 0 or done == len(flat):
        with open("experiments/sopbench-bank/results/full-eval-no-constraint-desc.json", "w") as f:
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

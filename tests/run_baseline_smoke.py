#!/usr/bin/env python3
"""Baseline run: no hypothesis modifications, real Bank_Strict."""
import os, sys, json, time
sys.path.insert(0, "/home/ubuntu/clawd/appleseed-flow")
sys.path.insert(0, "/home/ubuntu/clawd/.tmp/SOPBench")

from engine.autoresearch.evaluate_fn import make_evaluate_fn
from engine.autoresearch.llm_utils import LLMPricing

eval_fn = make_evaluate_fn(
    llm_url="http://192.168.1.136:11434",
    llm_model="ollama/qwen3.5:9b",
    tasks_path="/home/ubuntu/clawd/appleseed-flow/data/bank_tasks.json",
    project_dir="/home/ubuntu/clawd/appleseed-flow",
    think=False,
    compile_mode="agent_loop",
    agent_max_steps=10,
    pricing=LLMPricing(input_per_m_tokens=0.0, output_per_m_tokens=0.0),
)

# Run smoke (5 tasks) with NO hypothesis (baseline)
print("Running baseline smoke (5 tasks, no hypothesis)...")
t0 = time.time()
score, details = eval_fn(count=5, mode="smoke", hypothesis=None)
elapsed = time.time() - t0

print(f"\nBaseline smoke: {score:.4f} ({details['passed']}/{details['total_tasks']} passed)")
print(f"Completion: {details.get('completed', 0)}/{details['total_tasks']}")
print(f"Elapsed: {elapsed:.1f}s")
print(f"Errors: {details.get('error_breakdown', {})}")

# Show per-task results
for tr in details.get('task_results', []):
    status = "✅" if tr.get('passed') else "❌"
    print(f"  {status} {tr['label']}: passed={tr.get('passed')} reason={tr.get('failure_reason')} completed={tr.get('completed')} steps={tr.get('steps_taken', 0)}")

# Save results
outdir = "/home/ubuntu/clawd/appleseed-flow/experiments/sopbench-bank/baseline-run"
os.makedirs(outdir, exist_ok=True)
with open(os.path.join(outdir, "baseline_results.json"), "w") as f:
    json.dump({"score": score, "details": {k: v for k, v in details.items() if k != "task_results"}, "elapsed": elapsed}, f, indent=2, default=str)
print(f"\nResults saved to {outdir}/baseline_results.json")

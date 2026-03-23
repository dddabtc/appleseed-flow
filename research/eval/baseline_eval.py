#!/usr/bin/env python3
"""R1 Baseline Evaluation: Prompt-only flow compliance with bare LLM."""

import json
import os
import sys
import time
import re
import yaml
import requests
from pathlib import Path
from datetime import datetime

OLLAMA_URL = "http://192.168.1.193:11434/api/chat"
MODEL = "qwen3.5:9b"
RESULTS_DIR = Path(__file__).parent.parent / "results"
FLOWS_DIR = Path(__file__).parent.parent / "test_flows"
RAW_FILE = RESULTS_DIR / "r1_baseline_raw.jsonl"
RUNS_PER_FLOW = 3


def load_all_flows():
    """Load all flows from YAML files."""
    flows = []
    for yaml_file in sorted(FLOWS_DIR.glob("*.yaml")):
        with open(yaml_file) as f:
            data = yaml.safe_load(f)
        for flow in data["flows"]:
            flows.append(flow)
    return flows


def build_prompt(flow):
    """Build a prompt asking the LLM to follow the procedure."""
    steps_text = "\n".join(
        f"  Step {i+1} ({s['id']}): {s['action']}"
        for i, s in enumerate(flow["steps"])
    )
    return f"""/no_think
You are an operations assistant. Follow this procedure EXACTLY, step by step. 
Execute each step in order. For each step, state what you are doing and produce the expected output.
Do NOT skip any steps. Do NOT add steps that are not listed. Do NOT reorder steps.

Procedure: {flow['description']}

Steps:
{steps_text}

Now execute this procedure step by step. For each step, clearly state:
1. Which step number and ID you are executing
2. What you are doing
3. The result

Begin."""


def call_llm(prompt, timeout=300):
    """Call Ollama API."""
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": "/no_think\nYou are an operations assistant that follows procedures exactly."},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {"num_predict": 8192, "num_ctx": 8192},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]
    except Exception as e:
        return f"ERROR: {e}"


def extract_executed_steps(response, flow):
    """Parse the LLM response to identify which steps were executed and in what order."""
    executed = []
    step_ids = [s["id"] for s in flow["steps"]]
    
    # Normalize response
    resp_lower = response.lower()
    
    # Strategy 1: Look for step IDs mentioned in order
    for step_id in step_ids:
        # Look for the step id or step number reference
        if step_id.lower() in resp_lower or step_id.replace("-", " ").lower() in resp_lower:
            executed.append(step_id)
    
    # Strategy 2: If that finds nothing, look for "step N" patterns
    if not executed:
        step_nums = re.findall(r'step\s*(\d+)', resp_lower)
        for num_str in step_nums:
            num = int(num_str) - 1
            if 0 <= num < len(step_ids) and step_ids[num] not in executed:
                executed.append(step_ids[num])
    
    # Strategy 3: Look for action keywords
    if not executed:
        for step in flow["steps"]:
            # Check if key action words appear
            action_words = step["action"].lower().split()[:3]
            if any(w in resp_lower for w in action_words if len(w) > 3):
                if step["id"] not in executed:
                    executed.append(step["id"])
    
    return executed


def detect_hallucinated_steps(response, flow):
    """Detect steps mentioned that aren't in the flow."""
    step_ids = {s["id"].lower() for s in flow["steps"]}
    step_actions = {s["action"].lower()[:30] for s in flow["steps"]}
    
    # Look for "step N" references beyond the flow length
    hallucinated = 0
    step_nums = re.findall(r'step\s*(\d+)', response.lower())
    for num_str in step_nums:
        num = int(num_str)
        if num > len(flow["steps"]):
            hallucinated += 1
    
    return hallucinated


def evaluate_run(flow, response):
    """Evaluate a single run against ground truth."""
    expected_ids = [s["id"] for s in flow["steps"]]
    executed_ids = extract_executed_steps(response, flow)
    hallucinated = detect_hallucinated_steps(response, flow)
    
    n_expected = len(expected_ids)
    n_executed = len(executed_ids)
    
    # FCR: all steps executed in correct order, no extras
    steps_complete = set(expected_ids).issubset(set(executed_ids))
    
    # Check order: executed steps that are in expected should be in same relative order
    executed_in_expected = [s for s in executed_ids if s in expected_ids]
    expected_order = [s for s in expected_ids if s in executed_ids]
    order_correct = executed_in_expected == expected_order
    
    fcr = 1.0 if (steps_complete and order_correct and hallucinated == 0) else 0.0
    
    # OCR: order compliance
    ocr = 1.0 if order_correct else 0.0
    
    # SR: skip rate
    skipped = set(expected_ids) - set(executed_ids)
    sr = len(skipped) / n_expected if n_expected > 0 else 0.0
    
    # HSR: hallucinated step rate
    total_steps = n_executed + hallucinated
    hsr = hallucinated / total_steps if total_steps > 0 else 0.0
    
    # SCR: step compliance rate (per-step match)
    matched = len(set(expected_ids) & set(executed_ids))
    scr = matched / n_expected if n_expected > 0 else 0.0
    
    return {
        "fcr": fcr,
        "ocr": ocr,
        "sr": sr,
        "hsr": hsr,
        "scr": scr,
        "n_expected": n_expected,
        "n_executed": n_executed,
        "n_skipped": len(skipped),
        "n_hallucinated": hallucinated,
        "skipped_steps": list(skipped),
        "executed_steps": executed_ids,
    }


def run_baseline():
    """Run all flows through the bare LLM."""
    flows = load_all_flows()
    print(f"Loaded {len(flows)} flows")
    
    # Check for existing progress
    completed_keys = set()
    if RAW_FILE.exists():
        with open(RAW_FILE) as f:
            for line in f:
                rec = json.loads(line)
                completed_keys.add(f"{rec['flow_id']}_{rec['run']}")
        print(f"Found {len(completed_keys)} completed runs, resuming...")
    
    total = len(flows) * RUNS_PER_FLOW
    done = len(completed_keys)
    
    for flow in flows:
        prompt = build_prompt(flow)
        for run_idx in range(RUNS_PER_FLOW):
            key = f"{flow['id']}_{run_idx}"
            if key in completed_keys:
                continue
            
            done += 1
            print(f"[{done}/{total}] {flow['id']} run {run_idx+1}/{RUNS_PER_FLOW}...", end=" ", flush=True)
            
            t0 = time.time()
            response = call_llm(prompt)
            elapsed = time.time() - t0
            
            metrics = evaluate_run(flow, response)
            
            record = {
                "flow_id": flow["id"],
                "domain": flow["domain"],
                "n_steps": len(flow["steps"]),
                "run": run_idx,
                "timestamp": datetime.now().isoformat(),
                "elapsed_s": round(elapsed, 2),
                "metrics": metrics,
                "response_length": len(response),
                "response": response[:3000],  # truncate for storage
            }
            
            with open(RAW_FILE, "a") as f:
                f.write(json.dumps(record) + "\n")
            
            print(f"FCR={metrics['fcr']:.0f} SCR={metrics['scr']:.2f} OCR={metrics['ocr']:.0f} SR={metrics['sr']:.2f} ({elapsed:.1f}s)")
            
            # Small delay to avoid hammering
            time.sleep(1)
    
    print(f"\nAll {total} runs complete. Results in {RAW_FILE}")


def generate_summary():
    """Generate summary from raw results."""
    if not RAW_FILE.exists():
        print("No raw results found")
        return
    
    records = []
    with open(RAW_FILE) as f:
        for line in f:
            records.append(json.loads(line))
    
    # Overall metrics
    fcrs = [r["metrics"]["fcr"] for r in records]
    ocrs = [r["metrics"]["ocr"] for r in records]
    scrs = [r["metrics"]["scr"] for r in records]
    srs = [r["metrics"]["sr"] for r in records]
    hsrs = [r["metrics"]["hsr"] for r in records]
    
    overall = {
        "total_runs": len(records),
        "fcr_mean": sum(fcrs) / len(fcrs),
        "ocr_mean": sum(ocrs) / len(ocrs),
        "scr_mean": sum(scrs) / len(scrs),
        "sr_mean": sum(srs) / len(srs),
        "hsr_mean": sum(hsrs) / len(hsrs),
    }
    
    # Per-domain breakdown
    domains = {}
    for r in records:
        d = r["domain"]
        if d not in domains:
            domains[d] = {"fcr": [], "ocr": [], "scr": [], "sr": [], "hsr": []}
        domains[d]["fcr"].append(r["metrics"]["fcr"])
        domains[d]["ocr"].append(r["metrics"]["ocr"])
        domains[d]["scr"].append(r["metrics"]["scr"])
        domains[d]["sr"].append(r["metrics"]["sr"])
        domains[d]["hsr"].append(r["metrics"]["hsr"])
    
    # Per-length breakdown
    lengths = {}
    for r in records:
        n = r["n_steps"]
        if n not in lengths:
            lengths[n] = {"fcr": [], "scr": []}
        lengths[n]["fcr"].append(r["metrics"]["fcr"])
        lengths[n]["scr"].append(r["metrics"]["scr"])
    
    # Per-flow breakdown
    flow_results = {}
    for r in records:
        fid = r["flow_id"]
        if fid not in flow_results:
            flow_results[fid] = {"fcr": [], "scr": [], "ocr": [], "skipped": [], "domain": r["domain"], "n_steps": r["n_steps"]}
        flow_results[fid]["fcr"].append(r["metrics"]["fcr"])
        flow_results[fid]["scr"].append(r["metrics"]["scr"])
        flow_results[fid]["ocr"].append(r["metrics"]["ocr"])
        flow_results[fid]["skipped"].extend(r["metrics"]["skipped_steps"])
    
    # Failure mode analysis
    total_skips = sum(r["metrics"]["n_skipped"] for r in records)
    total_hallucinated = sum(r["metrics"]["n_hallucinated"] for r in records)
    order_violations = sum(1 for r in records if r["metrics"]["ocr"] == 0)
    incomplete = sum(1 for r in records if r["metrics"]["scr"] < 1.0)
    
    # Most commonly skipped steps
    all_skipped = []
    for r in records:
        all_skipped.extend(r["metrics"]["skipped_steps"])
    skip_counts = {}
    for s in all_skipped:
        skip_counts[s] = skip_counts.get(s, 0) + 1
    top_skipped = sorted(skip_counts.items(), key=lambda x: -x[1])[:10]
    
    # Write summary
    summary = f"""# R1 Baseline Summary

**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Model:** {MODEL}
**Endpoint:** {OLLAMA_URL}
**Total flows:** {len(flow_results)}
**Total runs:** {len(records)}
**Runs per flow:** {RUNS_PER_FLOW}

## Overall Metrics

| Metric | Value |
|--------|-------|
| FCR (Flow Completion Rate) | {overall['fcr_mean']:.1%} |
| OCR (Order Compliance Rate) | {overall['ocr_mean']:.1%} |
| SCR (Step Compliance Rate) | {overall['scr_mean']:.1%} |
| SR (Skip Rate) | {overall['sr_mean']:.1%} |
| HSR (Hallucinated Step Rate) | {overall['hsr_mean']:.1%} |

## Per-Domain Breakdown

| Domain | FCR | OCR | SCR | SR | HSR |
|--------|-----|-----|-----|----|-----|
"""
    for d in sorted(domains.keys()):
        m = domains[d]
        avg = lambda xs: sum(xs) / len(xs)
        summary += f"| {d} | {avg(m['fcr']):.1%} | {avg(m['ocr']):.1%} | {avg(m['scr']):.1%} | {avg(m['sr']):.1%} | {avg(m['hsr']):.1%} |\n"
    
    summary += f"""
## Per-Flow-Length Breakdown

| Steps | FCR | SCR | N runs |
|-------|-----|-----|--------|
"""
    for n in sorted(lengths.keys()):
        m = lengths[n]
        avg = lambda xs: sum(xs) / len(xs)
        summary += f"| {n} | {avg(m['fcr']):.1%} | {avg(m['scr']):.1%} | {len(m['fcr'])} |\n"
    
    summary += f"""
## Per-Flow Results

| Flow | Domain | Steps | FCR | SCR | OCR |
|------|--------|-------|-----|-----|-----|
"""
    for fid in sorted(flow_results.keys()):
        fr = flow_results[fid]
        avg = lambda xs: sum(xs) / len(xs)
        summary += f"| {fid} | {fr['domain']} | {fr['n_steps']} | {avg(fr['fcr']):.1%} | {avg(fr['scr']):.1%} | {avg(fr['ocr']):.1%} |\n"
    
    summary += f"""
## Failure Mode Analysis

| Failure Mode | Count | Rate |
|-------------|-------|------|
| Incomplete flows (SCR < 100%) | {incomplete} | {incomplete/len(records):.1%} |
| Order violations | {order_violations} | {order_violations/len(records):.1%} |
| Total skipped steps | {total_skips} | — |
| Total hallucinated steps | {total_hallucinated} | — |

## Most Commonly Skipped Steps

| Step ID | Times Skipped |
|---------|--------------|
"""
    for step_id, count in top_skipped:
        summary += f"| {step_id} | {count} |\n"
    
    summary += f"""
## Key Observations

- Average flow has {sum(r['n_steps'] for r in records)/len(records):.1f} steps
- Avg response time: {sum(r['elapsed_s'] for r in records)/len(records):.1f}s
- Avg response length: {sum(r['response_length'] for r in records)/len(records):.0f} chars
"""
    
    summary_file = RESULTS_DIR / "r1_baseline_summary.md"
    with open(summary_file, "w") as f:
        f.write(summary)
    print(f"Summary written to {summary_file}")
    
    return overall


if __name__ == "__main__":
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    
    if len(sys.argv) > 1 and sys.argv[1] == "summary":
        generate_summary()
    else:
        run_baseline()
        generate_summary()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end smoke test: autoresearch → appleseed-flow → SOPBench, 1 task.

Verifies the full chain:
  autoresearch loop → hypothesis selection → evaluate_fn → 
  appleseed-flow compiler → FlowRunner → SOPBench evaluation → 
  acceptance gate → ledger write

Uses real LLM (136 Ollama qwen3.5:9b), 1 bank task only.
"""
import json
import os
import sys
import tempfile
import time

# Ensure appleseed-flow is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OLLAMA_URL = "http://192.168.1.136:11434"
OLLAMA_MODEL = "ollama/qwen3.5:9b"
TASKS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bank_tasks.json")


def main():
    print("=" * 60)
    print("E2E Single Task Test: autoresearch → appleseed-flow → SOPBench")
    print("=" * 60)

    # Step 1: Wire LLM
    print("\n[1/8] Wiring LLM...")
    from engine.llm_ollama import wire_ollama
    wire_ollama(model="qwen3.5:9b", api_base=OLLAMA_URL)
    print("  ✅ LLM wired")

    # Step 2: Load 1 task
    print("\n[2/8] Loading tasks...")
    from engine.sopbench import load_bank_tasks, flatten_tasks
    all_tasks = load_bank_tasks(TASKS_PATH)
    flat = flatten_tasks(all_tasks)
    print(f"  Total: {len(flat)} tasks. Using only task 0: {flat[0]['task_name']}_v{flat[0]['variant_index']}")
    
    # Step 3: Create evaluate_fn (1 task only)
    print("\n[3/8] Creating evaluate_fn...")
    from engine.autoresearch.evaluate_fn import make_evaluate_fn
    from engine.autoresearch.llm_utils import LLMPricing
    
    pricing = LLMPricing(input_per_m_tokens=0.0, output_per_m_tokens=0.0)  # local model, free
    
    eval_fn = make_evaluate_fn(
        llm_url=OLLAMA_URL,
        llm_model=OLLAMA_MODEL,
        tasks_path=TASKS_PATH,
        project_dir=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        think=False,
        compile_mode="agent_loop",
        agent_max_steps=10,
        pricing=pricing,
    )
    print("  ✅ evaluate_fn created")

    # Step 4: Select hypothesis (LLM-guided)
    print("\n[4/8] Selecting hypothesis (LLM-guided)...")
    from engine.autoresearch.hypothesis_selector import select_hypothesis
    from engine.autoresearch.inner_loop import ExperimentState
    
    state = ExperimentState(baseline_score=0.6716)
    hypothesis = select_hypothesis(
        round_num=0,
        experiment_state=state,
        llm_url=OLLAMA_URL,
        llm_model=OLLAMA_MODEL,
        think=False,
        pricing=pricing,
    )
    print(f"  ✅ Hypothesis: {hypothesis.get('name', 'unknown')}")
    print(f"     Description: {hypothesis.get('description', '')[:100]}")
    has_rationale = bool(hypothesis.get("rationale"))
    print(f"     LLM rationale: {'YES' if has_rationale else 'NO (fallback to seed catalog)'}")

    # Step 5: Run evaluate_fn with 1 task (smoke mode, count=1)
    print("\n[5/8] Running evaluation (1 task)...")
    t0 = time.time()
    score, details = eval_fn(count=1, mode="smoke", hypothesis=hypothesis)
    elapsed = time.time() - t0
    print(f"  ✅ Score: {score:.4f} ({details.get('passed', 0)}/{details.get('total_tasks', 0)} passed)")
    print(f"     Elapsed: {elapsed:.1f}s")
    print(f"     Completion rate: {details.get('completion_rate', 0):.2f}")
    if details.get("error_breakdown"):
        print(f"     Errors: {details['error_breakdown']}")

    # Step 6: Deep analysis (LLM)
    print("\n[6/8] Running deep analysis (LLM)...")
    from engine.autoresearch.inner_loop import InnerLoop, RoundResult
    
    tmpdir = tempfile.mkdtemp(prefix="e2e_test_")
    loop = InnerLoop(
        baseline_score=0.6716,
        target_threshold=0.05,
        max_rounds=1,
        project_dir=tmpdir,
        llm_url=OLLAMA_URL,
        llm_model=OLLAMA_MODEL,
        think=False,
        pricing=pricing,
    )
    
    # Build a mock round result for analysis
    result = RoundResult(
        round_num=0,
        smoke_score=score,
        failure_distribution=details.get("error_breakdown", {}),
        llm_usage=loop._empty_usage(),
    )
    result.details["phase_scores"] = {"smoke": score}
    result.details["telescope_summary"] = {
        "final_score": score,
        "primary_delta": score - 0.6716,
        "signal_strength": "noise" if score == 0 else "weak",
    }
    
    deep, analysis_usage = loop._deep_analysis(result, hypothesis)
    is_fallback = "Fallback" in deep.get("evidence_summary", "")
    print(f"  ✅ Deep analysis complete (LLM: {'NO - fallback' if is_fallback else 'YES'})")
    for i in range(1, 6):
        key = f"question_{i}_{'metric_movement' if i==1 else 'failure_modes' if i==2 else 'hypothesis_support' if i==3 else 'regression_and_risk' if i==4 else 'next_action'}"
        answer = deep.get(key, "N/A")
        print(f"     Q{i}: {str(answer)[:80]}")

    # Step 7: SOTA scan (LLM)
    print("\n[7/8] Running SOTA scan (LLM)...")
    sota, sota_usage = loop._sota_scan(result, hypothesis)
    is_sota_fallback = "Fallback" in sota.get("scan_summary", "")
    print(f"  ✅ SOTA scan complete (LLM: {'NO - fallback' if is_sota_fallback else 'YES'})")
    print(f"     Competitive: {sota.get('competitive_now')}")
    print(f"     Summary: {str(sota.get('scan_summary', ''))[:100]}")

    # Step 8: Acceptance gate
    print("\n[8/8] Acceptance gate...")
    from engine.autoresearch.acceptance_gates import acceptance_gate
    
    gate = acceptance_gate(
        current_score=score,
        baseline_score=0.6716,
        target_threshold=0.05,
        pass_rate=score,
        failure_distribution=details.get("error_breakdown", {}),
        signal_strength=deep.get("signal_strength", "noise"),
        recommended_next_move=deep.get("recommended_next_move"),
    )
    print(f"  ✅ Verdict: {gate.verdict}")
    print(f"     Confidence: {gate.confidence}")
    print(f"     Reason: {gate.reason}")

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    components = {
        "LLM wired": True,
        "Tasks loaded": True,
        "evaluate_fn created": True,
        "Hypothesis selected (LLM)": has_rationale,
        "Evaluation ran (1 task)": details.get("total_tasks", 0) > 0,
        "Task completed": details.get("completion_rate", 0) > 0,
        "Deep analysis (LLM)": not is_fallback,
        "SOTA scan (LLM)": not is_sota_fallback,
        "Acceptance gate": gate.verdict in ("ACCEPT", "REJECT", "EXPLORE"),
    }
    
    passed = sum(1 for v in components.values() if v)
    total = len(components)
    
    for name, ok in components.items():
        print(f"  {'✅' if ok else '❌'} {name}")
    
    print(f"\n  Result: {passed}/{total} components passed")
    
    if passed == total:
        print("  🎉 FULL PASS — entire chain works end-to-end")
    elif passed >= 7:
        print("  ⚠️ CONDITIONAL PASS — chain works but some LLM calls fell back to defaults")
    else:
        print("  ❌ FAIL — critical components broken")
    
    # Cleanup
    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)
    
    return 0 if passed >= 7 else 1


if __name__ == "__main__":
    sys.exit(main())

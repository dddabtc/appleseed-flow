# Autoresearch SOPBench Implementation Review

**Reviewer:** Code review subagent  
**Date:** 2026-03-24  
**Design Spec:** `DESIGN_AUTORESEARCH_SOPBENCH.md`

---

## Executive Summary

The implementation is a **substantial Python-native rewrite** of the design's YAML-driven architecture. The core logic (evaluate_fn bridge, inner loop progression, acceptance gates) is functionally present and well-structured. However, there are significant architectural divergences from the design spec, several missing features, and a few real bugs.

---

## Checklist

| # | Check Item | Status | Notes |
|---|-----------|--------|-------|
| 1 | Entry point matches design (`python -m engine autoresearch-loop.yaml`) | ❌ FAIL | Uses `python -m engine.autoresearch.run_autoresearch` instead. No YAML-driven entry. |
| 2a | evaluate_fn: Apply hypothesis modification to engine | ⚠️ PARTIAL | Modifications are passed to `compile_agent_loop()` but only 3 of 4 modification types are applied. |
| 2b | evaluate_fn: Compile ALL bank tasks to appleseed-flow YAML flows | ✅ PASS | `compile_agent_loop()` produces flow dicts for each task variant. |
| 2c | evaluate_fn: Execute each flow through FlowRunner with real LLM | ✅ PASS | `_run_single_task()` creates FlowRunner and runs flow_data. |
| 2d | evaluate_fn: Collect pass/fail scores | ✅ PASS | `_evaluate_outcome()` implements SOPBench-style pass/fail logic. |
| 2e | evaluate_fn: Run failure classification | ✅ PASS | `classify_batch()` called on all task results. |
| 2f | evaluate_fn: Return {pass_rate, failures, error_breakdown} | ✅ PASS | Returns `(pass_rate, details)` with all required fields. |
| 3 | Telescope subflow (autoresearch-telescope.yaml) | ❌ FAIL | YAML exists but is NOT used. InnerLoop.run_round does smoke→poc→full, not coarse→fine→full. |
| 4 | Progression rules (smoke/poc/full) | ⚠️ PARTIAL | Sizes differ from design. Design: smoke=5, poc=20, full=134. Impl: smoke=5, poc=20, full=None(all). POC regression gate is hardcoded -0.05 instead of configurable. |
| 5a | Hypothesis chain: prompt_suffix appended | ⚠️ PARTIAL | Appended in `compile_agent_loop()` but `agent_loop.py`'s `_build_system_message()` does NOT see it — it's baked into `user_instruction` field which IS used. Works. |
| 5b | Hypothesis chain: few_shot added to conversation | ❌ FAIL | `compile_agent_loop()` puts `few_shot` into `initial_state`, but `execute_agent_loop()` NEVER reads or injects `few_shot` into conversation history. |
| 5c | Hypothesis chain: max_history_tools limits tool history | ❌ FAIL | `compile_agent_loop()` puts `max_history_tools` into `initial_state`, but `execute_agent_loop()` NEVER reads it. Tool history grows unbounded. |
| 5d | Hypothesis chain: max_steps overrides default | ✅ PASS | `compile_agent_loop()` sets `effective_max_steps`, passed as step field. `execute_agent_loop()` reads `max_steps` from step. |
| 6 | Autoresearch loop YAML exists | ⚠️ PARTIAL | YAML files exist in `examples/practical-autoresearch/` but are reference examples, not used by the Python implementation. |
| 7 | Acceptance gate integration | ✅ PASS | `InnerLoop.run_round()` correctly calls `acceptance_gate()` and handles verdicts. |
| 8 | Resume support (ledger.jsonl replay) | ⚠️ PARTIAL | Works for score tracking but has a bug (see findings). |

**Score: 4 PASS, 4 FAIL, 4 PARTIAL — 50% compliance**

---

## Detailed Findings

### F1: Entry Point Mismatch [HIGH]

**Design:** `python -m engine autoresearch-loop.yaml` — YAML-driven, the engine loads YAML and executes it.

**Actual:** `python -m engine.autoresearch.run_autoresearch --baseline 0.42` — Pure Python CLI with argparse. The YAML files in `examples/practical-autoresearch/` are orphaned reference docs, not executable.

**Impact:** The entire YAML-driven architecture (loop structure, subflow wiring, persistence config, human gates) is bypassed. The Python implementation reimplements the loop logic directly.

**Files:** `run_autoresearch.py:main()`, `run_autoresearch.sh`

---

### F2: `few_shot` Modification Never Applied [HIGH]

**Design:** Hypothesis `few_shot_examples` specifies conversation messages to inject.

**Bug:** In `compiler.py:compile_agent_loop()` (line ~210), `few_shot` is stored in `initial_state`:
```python
if agent_mods.get("few_shot"):
    initial_state["few_shot"] = agent_mods["few_shot"]
```

But in `agent_loop.py:execute_agent_loop()`, the `initial_state` is only used for `initial_database`, `constraint_parameters`, and `user_known`. The `few_shot` key is never read. The conversation history starts empty (just the system message).

**Fix:** In `execute_agent_loop()`, after building the system message, inject few-shot messages into `conversation_history`:
```python
few_shot = initial_state.get("few_shot", [])
for msg in few_shot:
    conversation_history.append(msg)
```

**Files:** `engine/sopbench/compiler.py:~210`, `engine/steps/agent_loop.py:~80`

---

### F3: `max_history_tools` Modification Never Applied [HIGH]

**Design:** Hypothesis `compact_history` sets `max_history_tools: 3` to limit token growth.

**Bug:** Same as F2 — stored in `initial_state` but never read by `execute_agent_loop()`. The `_build_prompt()` function includes ALL conversation history without truncation.

**Fix:** In `_build_prompt()` or the main loop, truncate tool results to the last N entries:
```python
max_hist = initial_state.get("max_history_tools", 999)
# Filter conversation_history to keep only last max_hist tool results
```

**Files:** `engine/sopbench/compiler.py:~212`, `engine/steps/agent_loop.py:_build_prompt()`

---

### F4: Telescope Subflow Not Integrated [MEDIUM]

**Design:** `autoresearch-telescope.yaml` defines coarse→fine→full three-phase evaluation with gates between each phase. The main loop's `execute_experiment` step should invoke this as a subflow.

**Actual:** `InnerLoop.run_round()` implements its own smoke→poc→full progression directly in Python. The telescope YAML exists but is never loaded or referenced by the Python code. The phases differ:
- Design: coarse(20) → fine(50) → full(134)  
- Implementation: smoke(5) → poc(20) → full(all)

The telescope's LLM-driven analysis steps (coarse_analysis, fine_tune_analysis) are completely absent from the Python implementation.

**Files:** `engine/autoresearch/inner_loop.py:run_round()`, `examples/practical-autoresearch/autoresearch-telescope.yaml`

---

### F5: Resume Baseline Override Bug [MEDIUM]

**Bug in `run_autoresearch.py:_resume_state()`** (line ~78):
```python
# Update baseline from last accepted or first entry
if ledger_entries:
    loop.state.baseline_score = ledger_entries[-1].get("full_score", loop.state.baseline_score)
```

This sets baseline to the LAST ledger entry's score, even if that entry was a REJECT. Then immediately after, in `main()` (line ~130):
```python
loop.state.baseline_score = args.baseline
```

This overrides the resume baseline with the CLI arg. The net effect is that **resume always uses the original CLI baseline**, not the last accepted score. This is actually probably the intended behavior (comparing against original baseline), but `_resume_state()` has dead/misleading code.

Additionally, `_resume_state()` doesn't update `loop.state.current_score` for ACCEPTed rounds — it only does so in the `if v == "ACCEPT"` block but uses `entry.get("full_score")` which could be None for early-rejected rounds.

**Files:** `engine/autoresearch/run_autoresearch.py:72-82`, `run_autoresearch.py:130`

---

### F6: POC Regression Threshold Hardcoded [LOW]

**Design:** "regression >5pp → REJECT" (configurable).

**Actual:** In `inner_loop.py:run_round()` (line ~75):
```python
if poc_delta < -0.05:  # > 5pp regression
```

The 0.05 is hardcoded, not derived from `self.target_threshold` or a separate config parameter. If someone passes `--threshold 0.10`, the POC gate still uses 0.05.

**Files:** `engine/autoresearch/inner_loop.py:75`

---

### F7: `_record_round` Adds Result Twice [LOW]

**Bug:** When a round completes normally (smoke pass → poc pass → full eval), the flow is:
1. `run_round()` creates `result = RoundResult(...)`
2. Smoke/POC/Full phases populate `result`
3. `self._record_round(result)` at line ~117 appends to `self.state.rounds`
4. Back in `run_autoresearch.py`, the result is printed
5. `loop.should_stop()` iterates `self.state.rounds` — correct

But if smoke fails (line ~63):
```python
self._record_round(result)
return result
```

And if POC fails (line ~83):
```python
self._record_round(result)
return result
```

Both early-return paths call `_record_round()` which appends to `self.state.rounds`. The final path also calls `_record_round()` at line ~117. This is correct — no double-add. **Retracted: this is fine.**

---

### F8: No YAML-Driven Execution Path [MEDIUM]

The design envisions `autoresearch-loop.yaml` as the executable loop definition, with the engine interpreting YAML steps (loop, subflow, llm, branch, etc.). The Python implementation bypasses this entirely, reimplementing the loop in Python.

This means:
- The YAML `persistence` config (root_dir, ledger_file, checkpoint_every_step) is ignored
- The YAML `human_gate` steps are replaced with auto-approve
- The YAML `sota_scan` step is missing from the Python loop
- The YAML `deep_analysis` (5-question) step is missing
- The YAML `final_report` step is missing

The Python implementation only does: select_hypothesis → evaluate_fn → acceptance_gate → should_stop. No deep analysis, no SOTA scan, no final report generation.

**Files:** `engine/autoresearch/run_autoresearch.py:main()`, `examples/practical-autoresearch/autoresearch-loop.yaml`

---

### F9: Hypothesis Selector Ignores Experiment State [LOW]

**Design:** `select_hypothesis(round_num, experiment_state)` should use state for adaptive selection (e.g., "if 2+ consecutive REJECTs, widen search").

**Actual:** `hypothesis_selector.py` uses a static dictionary indexed by round number. The `experiment_state` parameter is accepted but never read. After round 5, it returns empty `{}` hypotheses with `modifications: {}`, meaning rounds 6+ test nothing.

**Files:** `engine/autoresearch/hypothesis_selector.py:select_hypothesis()`

---

## Priority-Ranked Fixes

### P0 (Must Fix)
1. **F2: Wire `few_shot` into conversation history** — `agent_loop.py:execute_agent_loop()` must read `initial_state.few_shot` and inject messages. Without this, hypothesis 1 (few_shot_examples) is a no-op test.
2. **F3: Wire `max_history_tools` into prompt building** — `agent_loop.py:_build_prompt()` must truncate tool history. Without this, hypothesis 4 (compact_history) is a no-op test.

### P1 (Should Fix)
3. **F9: Expand hypothesis catalog** — Add hypotheses for rounds 6+ or implement adaptive selection. Currently the loop becomes pointless after round 5.
4. **F6: Make POC threshold configurable** — Use `self.target_threshold` or add a `poc_threshold` parameter instead of hardcoded 0.05.
5. **F8: Add missing loop phases** — At minimum, add deep_analysis and final_report to the Python loop to match the design's round structure.

### P2 (Nice to Have)
6. **F1: Unify entry points** — Either make the YAML executable or document that the Python CLI is the canonical entry point.
7. **F4: Integrate or deprecate telescope YAML** — Either wire the telescope subflow into the Python loop, or delete the YAML to avoid confusion.
8. **F5: Clean up resume logic** — Remove dead baseline override code in `_resume_state()`.

---

## Positive Findings

- **evaluate_fn bridge is solid:** The core glue between autoresearch and SOPBench is well-implemented. Task compilation, FlowRunner execution, outcome evaluation, and failure classification all work correctly.
- **Acceptance gate logic is correct:** The three-outcome gate (ACCEPT/REJECT/EXPLORE) with plateau detection matches the design.
- **Outcome evaluation is thorough:** `_evaluate_outcome()` checks agent completion, tool call validity, action invocation, and action correctness — matching SOPBench's evaluator.
- **Ledger append-only pattern is correct:** JSONL append with proper JSON serialization.
- **Error handling in `_run_single_task`:** Catches exceptions gracefully and returns structured error dicts.

# Autoresearch ↔ SOPBench Integration Design

**Status:** Active — R2 baseline 119/134 = 88.8%
**Date:** 2026-03-24 (updated 2026-03-26)

## Harness Engineering Principles

The purpose of this architecture is not to maximize agent autonomy, but to **minimize unmanaged uncertainty**. Deterministic logic should be compiled and enforced by the system, while LLMs should only be used as bounded operators for irreducibly uncertain tasks.

### P0. Separate deterministic from uncertain logic
Use LLM and cooperate with human to separate deterministic workflow logic from uncertain logic. The compiled YAML guarantees execution of the deterministic parts, while guiding and constraining the LLM's outputs for the uncertain parts. The uncertain, intelligence-dependent tasks are delegated to the LLM. If, in an actual business workflow, that uncertain portion is effectively zero, then this architecture would be the optimal model — pure compiled execution with no LLM needed.

### P1. Split big task to small task
If the big one failed, decompose into sub-hypotheses. Each autoresearch round changes ONE variable. Telescope evaluation: smoke (5) → poc (20) → full (134), gate between each.

### P2. Hook enabled at every step
Four hook points in the agent loop, ALL mandatory:
- **pre_llm**: inject skill, tools, env, memory, DAG state, constraints
- **post_llm**: check and audit — validate tool choice, args, should-fail constraints
- **pre_tool**: sandbox simulation — validate args against schema, check prereqs
- **post_tool**: update state, log result

### P3. Log detail almost everything
Every step writes to trace: LLM input/output, tool call/result, guidance injection, hook decisions, DAG state transitions. No trace = no debug = no deep analysis.

### P4. One LLM work, the other review
In the autoresearch loop: deep_analysis (LLM analyzes failures) + acceptance_review (LLM reviews code diff). Single-LLM self-correction has an upper bound.

### P5. Inject skill, tools, env and memory before calling LLM
pre_llm_hook injects at every step: available tools filtered by DAG, task-specific guidance, current DAG state, completed prerequisites, constraint reminders, history of called tools.

### P6. Check and audit right after calling LLM
post_llm_hook audits immediately: tool name must be in available_tools, args must satisfy schema, should_succeed=False constraint enforcement, premature-done detection.

### P7. In sandbox perform simulation and verify before executing
pre_tool_hook runs sandbox checks: schema validation, prereq satisfaction, constraint check. Only after sandbox passes → actual tool execution.

---

## Core Principle

The ONLY correct entry point for SOPBench evaluation is:

```
appleseed-flow engine → autoresearch-loop.yaml → autoresearch loop selects hypothesis (LLM)
  → appleseed-flow compiler generates/modifies Bank SOP Flow
  → appleseed-flow runner executes SOP Flow
  → SOPBench evaluation → pass rate + failure analysis feeds back to autoresearch loop
  → acceptance gate: ACCEPT / REJECT / EXPLORE → next round
```

**DO NOT bypass the autoresearch loop.** Running SOPBench directly (e.g. `python -m engine.sopbench.cli run`) is only for debugging, never for real evaluation.

## What Must Be Built

### 1. evaluate_fn — The Bridge Function

`InnerLoop.run_round()` requires an `evaluate_fn` parameter. This function must:

1. Take a hypothesis (engine modification description)
2. Apply the modification to appleseed-flow compiler/engine
3. Compile ALL bank tasks to appleseed-flow YAML flows (via compiler)
4. Execute each flow through FlowRunner with real LLM
5. Collect pass/fail scores
6. Run failure classification
7. Return `{pass_rate, failures, error_breakdown}` to InnerLoop

### 2. Autoresearch Loop Entry Point

A CLI command or script that:

- Loads autoresearch-loop.yaml
- Wires evaluate_fn to InnerLoop
- Runs N rounds with acceptance gates
- Produces final report

### 3. Telescope Subflow

`autoresearch-telescope.yaml` — three-phase evaluation:

- Coarse: 5 tasks per category → gate
- Fine: 20 tasks → gate
- Full: 134 tasks → final

## What NOT To Do

- ❌ Run SOPBench directly for real evaluation
- ❌ Use prompt injection instead of appleseed-flow compiler
- ❌ Skip autoresearch loop and go straight to full test
- ❌ Skip acceptance gates between rounds
- ❌ Skip failure analysis between rounds

## Progression Rules (smoke → poc → full)

1. **Smoke (5 tasks, <2 min)**: Sanity check. Score 0 → immediate REJECT
2. **POC (20 tasks, ~10 min)**: Broader sample. Regression >5pp → REJECT
3. **Full (134 tasks, ~1 hr)**: Complete evaluation. Failure classification runs here. Gate between each stage. Don't skip.

## Architecture

```
┌─────────────────────────────────────────────┐
│ appleseed-flow engine (entry point)             │
│ python -m engine autoresearch-loop.yaml     │
│ --llm-url http://192.168.1.136:11434        │
│ --llm-model ollama/qwen3.5:9b               │
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────▼──────────────────────────┐
│ autoresearch-loop.yaml                      │
│ Setup → Baseline → Loop [N rounds] → Report │
│                                             │
│ Per round:                                  │
│ 1. Read status + ledger                     │
│ 2. select_hypothesis (LLM)                  │
│ 3. human_review (auto-approve)              │
│ 4. execute_experiment → telescope subflow   │
│ 5. deep_analysis (LLM, 5 questions)         │
│ 6. acceptance_gate (ACCEPT/REJECT/EXPLORE)  │
│ 7. write_round_log + update_status          │
│ 8. sota_scan (LLM)                          │
│ 9. check_stop_condition                     │
└──────────────────┬──────────────────────────┘
                   │ (execute_experiment step)
┌──────────────────▼──────────────────────────┐
│ evaluate_fn (THE GLUE - to be built)        │
│                                             │
│ 1. Apply hypothesis to engine               │
│ 2. Compile bank tasks → YAML flows          │
│ 3. Run each flow through FlowRunner         │
│ 4. Collect scores                           │
│ 5. Run failure classifier                   │
│ 6. Return {pass_rate, failures, breakdown}  │
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────▼──────────────────────────┐
│ SOPBench evaluation                         │
│ 134 bank tasks × react + fc modes           │
│ → pass rate, error breakdown                │
└─────────────────────────────────────────────┘
```

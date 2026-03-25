# Autoresearch ↔ SOPBench Integration Design

**Status:** Required — glue layer not yet built
**Date:** 2026-03-24

## Core Principle

The ONLY correct entry point for SOPBench evaluation is:

```
atlas-flow engine → autoresearch-loop.yaml → autoresearch loop selects hypothesis (LLM)
  → atlas-flow compiler generates/modifies Bank SOP Flow
  → atlas-flow runner executes SOP Flow
  → SOPBench evaluation → pass rate + failure analysis feeds back to autoresearch loop
  → acceptance gate: ACCEPT / REJECT / EXPLORE → next round
```

**DO NOT bypass the autoresearch loop.** Running SOPBench directly (e.g. `python -m engine.sopbench.cli run`) is only for debugging, never for real evaluation.

## What Must Be Built

### 1. evaluate_fn — The Bridge Function

`InnerLoop.run_round()` requires an `evaluate_fn` parameter. This function must:

1. Take a hypothesis (engine modification description)
2. Apply the modification to atlas-flow compiler/engine
3. Compile ALL bank tasks to atlas-flow YAML flows (via compiler)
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
- ❌ Use prompt injection instead of atlas-flow compiler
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
│ atlas-flow engine (entry point)             │
│ python -m engine autoresearch-loop.yaml     │
│ --llm-url http://192.168.1.136:11434       │
│ --llm-model ollama/qwen3.5:9b             │
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────▼──────────────────────────┐
│ autoresearch-loop.yaml                      │
│ Setup → Baseline → Loop [N rounds] → Report│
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

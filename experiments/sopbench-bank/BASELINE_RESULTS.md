# SOPBench Bank Baseline Results — R1/R2

**Date:** 2026-03-24
**Author:** Appleseed Flow autoresearch subagent

---

## Environment

| Parameter | Value |
|-----------|-------|
| **Machine** | CAAMDServer1 (192.168.1.193) |
| **OS** | Ubuntu on WSL2 (Linux 6.6.87.2-microsoft-standard-WSL2) |
| **Model** | qwen3.5:9b |
| **Backend** | Ollama (192.168.1.193:11434) |
| **Benchmark** | SOPBench Bank domain |
| **Total tasks** | 134 |
| **Evaluation date** | 2026-03-24 |
| **Modes tested** | react, fc (function calling) |

---

## Results Summary

| Round | Mode | Pass Rate | Total Pass | Total Fail | vs Baseline | vs Prev Round |
|-------|------|-----------|------------|------------|-------------|---------------|
| **Baseline** | react | 67.16% | 90 | 44 | — | — |
| **Baseline** | fc | 59.70% | 80 | 54 | — | — |
| **R1** | react | **71.64%** | 96 | 38 | +4.48pp | — |
| **R1** | fc | **BROKEN** | — | — | N/A | — |
| **R2** | react | **61.94%** | 83 | 51 | -5.22pp | **-9.70pp** |
| **R2** | fc | **Incomplete** | — | — | N/A | killed at 105/134 |

> ⚠️ **R1 fc failed** with `'NoneType' object has no attribute 'model_name_huggingface'` — a dummy-user-agent bug in the SOPBench wrapper. R2 fc was killed (SIGTERM) at task 105/134 before completing. No valid fc results were obtained in either round.

---

## R1 React — Error Breakdown

| Error Class | Baseline | R1 | Delta |
|-------------|----------|-----|-------|
| tool_call_errors | 2 | 0 | -2 ✅ |
| constraint_violations | 24 | 14 | -10 ✅ |
| dirgraph_violations | 31 | 18 | -13 ✅ |
| incorrect_action_calls | 20 | 25 | **+5** ❌ |
| database_mismatches | 7 | 7 | 0 |

**Key gain:** Constraint and dirgraph violations dropped significantly from prompt injection (appending SOP instructions to system prompt).

**Key regression:** Incorrect action calls increased by 5 — the model became more conservative about ordering but less precise about tool selection.

## R2 React — Error Breakdown

| Error Class | R1 | R2 | Delta |
|-------------|-----|-----|-------|
| tool_call_errors | 0 | 1 | +1 ❌ |
| constraint_violations | 14 | 33 | **+19** ❌❌ |
| dirgraph_violations | 18 | 39 | **+21** ❌❌ |
| incorrect_action_calls | 25 | 24 | -1 ✅ |
| database_mismatches | 7 | 13 | **+6** ❌ |

**R2 was a catastrophic regression.** The "lighter verification" prompt (changing "MUST follow" → "When handling") destroyed all gains from R1. The model reverted to skipping verification steps entirely.

---

## Methodology Assessment

### What was actually done

The "appleseed-flow intervention" for SOPBench was **prompt injection**, not flow compilation:

- Scripts (`r1_inject.py`, `r1_v2.py`, `r2_v2.py`) monkey-patch SOPBench's `task_initializer` by appending text blocks (`APPLESEED_SOP` / `APPLESEED_SOP_R2`) to assistant instructions
- SOPBench's standard `Swarm` runner handles tool execution
- SOPBench's standard `run_evaluation.py` handles evaluation
- **No appleseed-flow compiler, engine, runtime, constraint gates, or dirgraph enforcement was used**

### Methodology issues found

1. **No autoresearch-loop.yaml exists** — governance was manual
2. **Acceptance gates not enforced** — R1's +4.48pp was below the +5pp threshold but R2 proceeded anyway
3. **R2's regression was not caught** — the >3pp regression rule should have rejected R2
4. **R1 fc was broken** — R2 proceeded without fixing the fc wrapper first
5. **No error analysis before iterations** — no failed tasks were manually inspected to form hypotheses
6. **Competing run scripts** — standalone `r1_run.py` simulates tool results (meaningless), while `_v2` variants use real SOPBench execution

### Acceptance gates (from program.md)

| Gate | Criterion | Actual | Status |
|------|-----------|--------|--------|
| Improvement | react ≥ baseline + 5pp | +4.48pp | ❌ Below threshold |
| No regression | no mode drops >3pp | R2 react -9.70pp | ❌ Violated |
| Plateau | 2 consecutive <2pp improvement | N/A | Not reached |

---

## Top Failure Patterns

### 1. Dirgraph violations (39 in R2, 18 in R1, 31 baseline)
The model doesn't follow required action ordering. This is a structural problem — the dirgraph is a graph structure, not a linear checklist. Prompt injection alone cannot enforce this reliably.

### 2. Constraint violations (33 in R2, 14 in R1, 24 baseline)
Business constraint violations (limits, eligibility). R1's prompt injection helped by reminding the model to check constraints. R2's lighter approach broke this.

### 3. Incorrect action calls (24-25 in R1/R2, 20 baseline)
The model selects the wrong tool function. A reasoning problem not directly addressed by prompt injection.

### 4. Database mismatches (13 in R2, 7 baseline)
State tracking failures — the model doesn't correctly track database state after operations.

---

## What Needs to Change for Proper Evaluation

### Priority 1: Inspect actual failures
Manually review 10-15 failed tasks per error class before designing R3.

### Priority 2: Fix the fc wrapper
The `user.default_response` dummy agent bug must be resolved. FC results are needed for mode comparison.

### Priority 3: Address dirgraph violations structurally
Options: hardcoded action sequences per task type, runtime guardrails rejecting out-of-order calls, or few-shot examples with correct ordering.

### Priority 4: Address constraints with explicit parameter injection
Inject actual constraint parameters with specific pass/fail criteria instead of generic "check constraints" instructions.

### Priority 5: Use SOPBench properly
- Use `_inject`/`_v2` scripts (not standalone `r1_run.py` which simulates tool results)
- Ensure tool results come from SOPBench's actual database
- Run evaluation with same parameters as baseline

### Priority 6: Set up proper autoresearch governance
- Create `autoresearch-loop.yaml`
- Implement acceptance gate checks before each round
- Update `CURRENT_STATUS.md`
- Follow the autoresearch-status skill's canonical status file pattern

---

## Key Takeaways

1. **R1 react showed a real but modest improvement** (+4.48pp), primarily from reducing constraint and dirgraph violations via prompt injection
2. **R2 was a catastrophic regression** (-9.70pp) — prompt wording changes are fragile and unreliable
3. **FC mode was never successfully evaluated** in either round
4. **This was prompt injection, not appleseed-flow compilation** — no deterministic control flow, constraint gates, or dirgraph enforcement was used
5. **The biggest structural gap** is dirgraph enforcement — this needs runtime mechanisms, not just prompting
6. **The biggest methodological gap** is the lack of error analysis before designing interventions

---

*Generated from: `r1_react_run.log`, `r2_react_run.log`, `r1_fc_run.log`, `r2_fc_run.log`, `R1_R2_REVIEW.md`*
*appleseed-flow repo: [dddabtc/appleseed-flow](https://github.com/dddabtc/appleseed-flow)*

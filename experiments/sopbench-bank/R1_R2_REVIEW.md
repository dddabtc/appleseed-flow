# R1/R2 Review — Appleseed Flow × SOPBench Bank

**Date:** 2026-03-25
**Reviewer:** Subagent (autoresearch methodology audit)

---

## 1. Actual Results (verified from logs/eval)

| Round | Mode | Pass Rate | vs Baseline | vs Prev |
|-------|------|-----------|-------------|---------|
| Baseline | react | 67.16% | — | — |
| Baseline | fc | 59.70% | — | — |
| R1 | react | 71.64% | +4.48pp | — |
| R1 | fc | **BROKEN** | N/A | — |
| R2 | react | 61.94% | **-5.22pp** | **-9.70pp** |
| R2 | fc | **incomplete** (killed at 105/134) | N/A | — |

> ⚠️ **The numbers in the subagent task description (84.33%, 86.57%, 65.67%, 61.94%) do not match any verified eval output.** Actual logs show R1 react at 71.64% and R2 react at 61.94%. These numbers need to be traced — they may come from a different model or a misread eval file.

### R1 React Error Breakdown

| Error Class | Baseline | R1 | Delta |
|---|---|---|---|
| tool_call_errors | 2 | 0 | -2 ✅ |
| constraint_violations | 24 | 14 | -10 ✅ |
| dirgraph_violations | 31 | 18 | -13 ✅ |
| incorrect_action_calls | 20 | 25 | **+5** ❌ |
| database_mismatches | 7 | 7 | 0 |

### R2 React Error Breakdown

| Error Class | R1 | R2 | Delta |
|---|---|---|---|
| tool_call_errors | 0 | 1 | +1 ❌ |
| constraint_violations | 14 | 33 | **+19** ❌❌ |
| dirgraph_violations | 18 | 39 | **+21** ❌❌ |
| incorrect_action_calls | 25 | 24 | -1 ✅ |
| database_mismatches | 7 | 13 | **+6** ❌ |

**R2 was a catastrophic regression.** Every metric except incorrect_action_calls got significantly worse. The "lighter verification" hypothesis backfired completely — the model reverted to skipping verification steps, losing all the gains from R1.

---

## 2. Architecture Assessment: NOT Using Appleseed-Flow

### What we're actually doing

There is **no appleseed-flow compiler, engine, or runtime** being used. What the scripts do:

1. **r1_inject.py** / **r1_v2.py**: Monkey-patch SOPBench's `task_initializer` output by appending a text block (`APPLESEED_SOP`) to the assistant instructions
2. **r2_v2.py**: Same approach, with a softer text block (`APPLESEED_SOP_R2`)
3. Run SOPBench's standard `Swarm` runner with modified prompts
4. Evaluate with SOPBench's standard `run_evaluation.py`

### What appleseed-flow actually is (from DESIGN.md)

> "The current local `~/.tmp/appleseed-flow` repository contains: design docs, research program, baseline eval artifacts. It does **not** currently expose a complete local runner/compiler/codegen stack."

### Verdict: This is prompt injection, not appleseed-flow

The "appleseed-flow intervention" is literally appending 10-20 lines of instruction text to SOPBench's system prompt. There is:
- ❌ No flow compilation
- ❌ No deterministic control flow
- ❌ No tool-call layer
- ❌ No constraint gates
- ❌ No dirgraph enforcement
- ❌ No code generation

What exists is a **prompting heuristic** — and a fairly basic one. The DESIGN.md is honest about this, but the program.md and R1_RESULTS.md frame it as "appleseed-flow deterministic SOP encoding," which overstates what's happening.

---

## 3. Methodology Issues

### 3a. No autoresearch-loop.yaml exists

The task description references `autoresearch-loop.yaml` — this file does not exist. The experiment governance is:
- A `program.md` (research plan)
- A `CURRENT_STATUS.md` (stale — still says "starting")
- A `ledger.jsonl` (3 entries: baseline, R1 react, R2 react)
- Run scripts + logs

There is no automated loop, no acceptance gate enforcement, no plateau detection. Everything is manual.

### 3b. Acceptance gates not enforced

From `program.md`:
- Acceptance threshold: react ≥ baseline + 5pp → **R1 got +4.48pp (close but below threshold)**
- Regression rule: reject if any mode drops >3pp → **R2 react dropped 9.70pp, should have been rejected**
- Plateau rule: if 2 consecutive rounds show <2pp improvement → **Not triggered yet (only R1 was positive)**

In practice, R2 was run without checking whether R1 met acceptance, and R2's regression was not flagged.

### 3c. R1 fc was broken, never fixed before R2

R1 fc failed with `'NoneType' object has no attribute 'model_name_huggingface'` — a dummy-user-agent bug in the wrapper. R2 was supposed to fix this (added `user.default_response`), but R2 fc was killed at task 105/134 (received signal 15). No fc eval was completed.

### 3d. No actual error analysis driving iterations

R1's `R1_RESULTS.md` says incorrect_action_calls increased by 5 and attributes it to "model being too conservative." R2's hypothesis ("reduce strictness") was based on this. But:
- No actual failed task interactions were inspected
- No per-task error samples were reviewed
- The hypothesis was a prompt word change ("MUST follow" → "When handling"), not a structural fix

### 3e. Two competing run scripts

- `r1_run.py`: Standalone (doesn't use SOPBench runner at all — builds own messages, calls Ollama directly, simulates tool results with "executed successfully")
- `r1_inject.py`: SOPBench monkey-patch approach
- `r1_v2.py`: Clean SOPBench monkey-patch with retry
- `r2_v2.py`: Same pattern, softer prompt

Only the `_inject`/`_v2` variants actually use SOPBench's tool execution. The standalone `r1_run.py` **simulates all tool results** with `"Tool {func_name} executed successfully"` — which would produce meaningless eval results.

---

## 4. Systematic Failure Patterns

### Top failure: dirgraph_violations (39 in R2, 18 in R1, 31 in baseline)

The model doesn't follow required action ordering. This is fundamentally a **structural problem** — the model needs to know which actions must precede others. Prompt injection alone cannot enforce this reliably because:
- The dirgraph is a graph structure, not a linear checklist
- The model can (and does) skip steps when it "thinks" they're unnecessary
- There's no runtime enforcement of ordering

### Second: constraint_violations (33 in R2, 14 in R1, 24 in baseline)

The model violates business constraints (limits, eligibility, etc.). R1's prompt injection helped here by reminding the model to check constraints. R2's lighter approach broke this.

### Third: incorrect_action_calls (24-25 across R1/R2, 20 in baseline)

The model calls the wrong tool. This is a **reasoning** problem — the model selects the wrong function. Neither prompt injection nor structural enforcement directly addresses this.

### Fourth: database_mismatches (13 in R2, 7 in baseline)

State tracking failures — the model doesn't correctly track what the database looks like after operations.

---

## 5. R3 Recommendations

### What NOT to do
- ❌ Don't just tweak the prompt wording again (R1→R2 showed this is fragile)
- ❌ Don't claim "appleseed-flow compilation" when it's prompt injection
- ❌ Don't skip error analysis

### What to do

#### Priority 1: Actually inspect failures
Before any R3 intervention, manually review 10-15 failed tasks per error class:
- Which dirgraph edges are being violated?
- Which constraints are most commonly broken?
- Which wrong actions are being called (and what should have been called)?

#### Priority 2: Fix the fc wrapper
R1 fc is broken. R2 fc was incomplete. The fc results are needed to compare modes. The `user.default_response` fix in r2_v2.py may help, but it was killed before completing.

#### Priority 3: Address dirgraph violations structurally
Options:
- **Hardcoded action sequences** per task type (e.g., "for credit card application: check_username → check_credit_score → apply_credit_card → exit")
- **Runtime guardrails** — post-process tool calls before execution, reject out-of-order calls
- **Few-shot examples** with correct ordering for each task type

#### Priority 4: Address constraint violations with explicit parameter checks
Instead of generic "check constraints," inject the actual constraint parameters with specific pass/fail criteria:
```
Before calling X, verify: amount ≤ {max_amount}, score ≥ {min_score}
```

#### Priority 5: Use SOPBench properly
- Use the inject/v2 approach (not standalone r1_run.py)
- Ensure tool results come from SOPBench's actual database, not simulated "success"
- Run evaluation with the same parameters as baseline

#### Priority 6: Set up proper autoresearch governance
- Create the missing `autoresearch-loop.yaml`
- Implement acceptance gate checks before proceeding to next round
- Update `CURRENT_STATUS.md` (still says "starting")
- Follow the autoresearch-status skill's canonical status file pattern

---

## 6. Summary

| Aspect | Assessment |
|---|---|
| R1 react result | Real improvement (+4.48pp), mostly from constraint/dirgraph reduction |
| R2 react result | Catastrophic regression (-9.70pp), all gains lost |
| FC mode | Never successfully evaluated (broken in R1, incomplete in R2) |
| Appleseed-flow usage | None — this is prompt injection, not appleseed-flow compilation |
| Methodology compliance | Low — no loop config, gates not enforced, no error analysis |
| Biggest win | Constraint violations can be reduced via SOP prompt injection |
| Biggest gap | Dirgraph violations need structural enforcement, not just prompting |
| Recommended next step | Manual error analysis of 15+ failed tasks per class, then targeted R3 |

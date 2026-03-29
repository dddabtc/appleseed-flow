# Experiment Report: `smoke5-debug`

## 1. Hypothesis

**Tested hypothesis:**  
Add a targeted prompt suffix instructing the agent to perform prerequisite checks separately for each entity in multi-entity actions, even when the same tool is reused.

**Why this was tested:**  
The proposed failure mode was that, in multi-entity actions such as transfers, the agent may validate only one entity and incorrectly treat that as satisfying prerequisites for all involved arguments. The suffix was intended to explicitly prevent this behavior by telling the model to verify prerequisites for **each distinct entity** before executing the final action.

**Expected effect:**  
- Eliminate or reduce multi-entity prerequisite misses
- Improve smoke score from the prior baseline
- Specifically fix transfer-style cases requiring distinct validation of source and destination entities

---

## 2. Modifications

### Intended change
The implementation plan called for modifying **only** the agent loop prompt assembly and appending the following exact suffix:

> “Before calling any final action that involves multiple entities (for example, source and destination accounts), verify that every required prerequisite is satisfied separately for each entity/argument. Do not treat one successful prerequisite tool call as satisfying repeated requirements with different arguments. If two usernames are involved, validate both usernames or use an allowed equivalent branch for each before the final action.”

### Scope of modification
Per the approach, the change should have been limited to one canonical prompt source such as:
- `agent/prompt.py`
- `agent/prompts.py`
- `src/agent/prompting.py`
- `src/agent_loop/prompt_builder.py`
- or equivalent prompt config

### Constraint
No changes were to be made to:
- tool logic
- DAG enforcement
- planner code
- action execution code

### Evidence status
The provided experiment record includes the **planned modification** in detail, but the run data does **not** include static confirmation that:
- the suffix was present in the built prompt,
- the canonical prompt source was updated,
- or the prompt was used by the evaluated run.

Because the evaluation contains **zero tasks**, there is no runtime evidence that the prompt change was actually exercised.

---

## 3. Results

## Headline metrics
- **Experiment score:** `0.00`
- **Baseline score:** `0.91`
- **Delta:** `-0.91`

This is a large apparent regression, but it is **not interpretable as model performance evidence** because the analysis explicitly reports **`sample_size = 0` / total tasks = 0**.

## Per-category / slice breakdown

### Slice: `None`
- **Delta:** `-1.0`
- **Sample size:** `0`
- **Reliable:** `false`
- **Current rate:** `0.0`
- **Previous rate:** `1.0`

### Slice: `dag_violation`
- **Delta:** `0.0`
- **Sample size:** `0`
- **Reliable:** `false`
- **Current rate:** `0.0`
- **Previous rate:** `0.0`

## Failure distribution change
- **Previous `dag_violation` count:** `1`
- **Current `dag_violation` count:** `0`
- **Delta:** `-1`

This reduction also cannot be treated as evidence because the current run had **no evaluated tasks**.

## Signal quality
- **Signal strength:** `noise`

The raw analysis explicitly states:
- “Observed regression in reported score, but there were zero evaluated tasks, so the delta cannot be treated as evidentiary.”
- “No failure-distribution comparison is possible because the current round has zero tasks and zero sampled failures.”

## Reported fixes
- `transfer_funds_v0`

This is listed under `fixes`, but with zero tasks evaluated, this should **not** be considered a validated fix.

---

## 4. Verdict

# REJECT

### Justification
The gate verdict is already:
- **Verdict:** `REJECT`
- **Reason:** `Score did not improve: 0.9100 → 0.0000 (Δ=-0.9100, threshold=0.02).`

That gate decision is directionally correct for release purposes, but the deeper reason for rejection is stronger:

1. **The run is invalid for inference.**
   - Total evaluated tasks were effectively `0`.
   - All slice metrics are marked **unreliable**.
   - No task-level evidence exists for the target hypothesis.

2. **The reported regression is non-actionable.**
   - A drop from `0.91` to `0.00` with `n=0` indicates a likely evaluation or reporting artifact, not demonstrated model degradation.

3. **The experiment did not produce evidence on the actual hypothesis.**
   - The hypothesis concerns multi-entity prerequisite checking.
   - There are no evaluated examples showing whether the agent did or did not perform distinct checks per entity.

### Practical interpretation
Reject this experiment result as a basis for prompt decisions. Do **not** conclude that the suffix helps or hurts. The run must be treated as invalid until the evaluation pipeline is corrected and rerun on a nonzero matched task set.

---

## 5. Failure Analysis

## Summary
There are **no sampled failures** in the current run:
- `sampled_failures: {}`
- `failure_classification: {}`
- current task count effectively `0`

Therefore, failure analysis must focus on **evaluation-process failure**, not model behavior.

## Categorized failures

### A. Evaluation pipeline / reporting failure
**Evidence:**
- Total task count is effectively zero
- All slices have `sample_size: 0`
- Signal strength is `noise`
- Analysis explicitly warns of `baseline_drift`
- Raw analysis states the score collapse is likely an “evaluation/reporting artifact until proven otherwise”

**Impact:**  
This invalidates any score-based interpretation.

**Example from analysis:**  
- “Zero evaluated tasks prevents any valid conclusion about metric movement.”
- “The reported score collapse with n=0 suggests an evaluation/reporting artifact until proven otherwise.”

---

### B. Shallow reporting
**Evidence:**
- No trace examples
- No tool-call logs
- No prompt-render confirmation
- No task-level outcomes tied to the hypothesis

**Impact:**  
Even if the prompt changed, the report provides no proof that:
- the suffix was injected,
- the run used the updated prompt,
- or the transfer/multi-entity cases executed.

**Detected failure modes:**
- `shallow_reporting`

---

### C. Hypothesis-target mismatch in evidence
**Evidence:**  
The hypothesis concerns multi-entity prerequisite validation, but:
- no multi-entity tasks were evaluated,
- no action traces were shown,
- no per-entity validation sequence was inspected.

**Impact:**  
The experiment cannot confirm or refute the intended mechanism.

**Detected failure modes:**
- `multi_variable_confusion`
- `regression_ignorance`

---

## What cannot be claimed
Because `n=0`, the following claims are unsupported:
- that the suffix fixed `transfer_funds_v0`
- that DAG violations improved
- that score regressed due to prompt wording
- that token usage changed meaningfully
- that the model followed or ignored the new instruction

---

## 6. Baseline Comparison

## Overall score comparison
- **Baseline:** `0.91`
- **Current:** `0.00`
- **Absolute delta:** `-0.91`

On paper this is a severe regression. In practice, it is **not valid evidence**, because the current run evaluated zero tasks.

## Reliability of baseline comparison
The baseline comparison is explicitly unreliable due to:
- **current sample size = 0**
- no matched task set confirmation
- baseline drift concern raised in analysis

## Regressions
- **Reported regressions:** `[]`

No concrete task regressions were identified.

## Fixes
- **Reported fixes:** `["transfer_funds_v0"]`

This should be treated as **unverified**, because there are no actual current-round task outcomes supporting it.

## Slice-level baseline comparison
- `None` slice dropped from `1.0` to `0.0`, but with `n=0`
- `dag_violation` stayed `0.0` to `0.0`, also with `n=0`

Neither slice comparison is reliable.

## Bottom line vs baseline
This experiment is **worse than baseline operationally** because it failed to produce a valid evaluation. The main regression is not model behavior; it is **experimental validity**.

---

## 7. Next

## Immediate next experiment
Do **not** iterate on prompt wording yet. First fix and audit the evaluation setup.

### Required next step
Rerun the same experiment with:
1. **Nonzero task count**
2. **Matched task set against baseline**
3. **Explicit inclusion of the multi-entity transfer scenarios**
4. **Prompt-render verification before execution**
5. **Trace capture for prerequisite tool calls**

## Specific investigation checklist

### A. Audit the pipeline
Verify:
- the smoke harness actually loaded tasks
- the experiment run used the intended dataset/split
- score computation handles empty runs correctly
- baseline and current are computed on comparable task sets

### B. Confirm the prompt change was active
Collect evidence:
- built prompt text
- exact suffix presence
- suffix count = 1
- prompt source path used by runtime

### C. Re-evaluate the target behavior
For each multi-entity transfer task, inspect whether traces look like:
- `validate_username(source_user)`
- `validate_username(destination_user)`
- `final_transfer(source_user, destination_user, amount)`

or an allowed equivalent branch per entity.

### D. Add task-level acceptance criteria
The next run should be judged on:
- **overall smoke score**
- **multi-entity prerequisite compliance rate**
- **count of tasks where both entities were separately validated**
- **token delta vs baseline**
- **single-entity regression rate**

## Recommended next experiment design
**Experiment:** rerun `smoke5-debug` unchanged after pipeline repair.  
**Reason:** current run provides no evidence, so changing the prompt again would compound uncertainty.

If the rerun is valid and still shows failures, then the next prompt iteration should test a more explicit constraint, for example:
- requiring the agent to enumerate all entities before the final action,
- or requiring a checklist-style confirmation that each argument has satisfied its prerequisite path.

## Decision for next move
**Next action:** `EXPLORE`, but only in the sense of **evaluation auditing and rerun**, not prompt redesign.

---

## Final Summary

- The experiment tested a reasonable hypothesis: adding a suffix to force per-entity prerequisite validation in multi-entity actions.
- The intended modification was narrowly scoped to the agent prompt only.
- The reported result was **0.00 vs 0.91 baseline (Δ=-0.91)**.
- However, the run had **zero evaluated tasks**, making all score and slice comparisons invalid.
- There is **no task-level evidence** showing whether the suffix improved or harmed behavior.
- **Final verdict: REJECT** the result as non-evidentiary and rerun after auditing the evaluation pipeline.
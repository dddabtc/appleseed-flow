# Experiment Report: Exp-filepoll-smoke

## 1. Hypothesis

**Tested hypothesis:** `runner file polling rewrite validation`

**Why this was tested:**  
The experiment was designed to validate whether a **runner file polling rewrite** preserves correct behavior for:

- **detached background execution**
- **artifact-based completion detection**

The core question was whether the file polling rewrite changes runtime behavior in a way that affects task success, especially for tasks that depend on correct execution sequencing and completion signaling.

## 2. Modifications

**Approach under test:** `validate detached background execution + artifact-based completion`

### Exact change scope provided
The data indicates that this experiment specifically tested a:

- **runner file polling rewrite**

and evaluated it under:

- **detached background execution**
- **artifact-based completion**

### What is explicitly known
From the provided experiment metadata, the tested modification was at the **runner/execution layer**, not a model-quality intervention. The experiment intent was infrastructure validation rather than prompt or policy tuning.

### What is not evidenced in the data
The provided record does **not** include:
- specific code diffs
- configuration key changes
- prompt changes
- exact polling interval, timeout, or artifact path changes

Therefore, the only evidence-supported statement is:

> The experiment modified the runner’s file polling behavior and evaluated whether detached execution plus artifact-based completion still functioned correctly.

## 3. Results

## Primary metric
- **Current score:** `0.80`
- **Baseline score:** `0.91`
- **Absolute delta:** `-0.11`

This is a regression of **11 percentage points absolute**.

## Improvement status
- **Metric improved:** `false`
- **Signal strength:** `weak`

## Slice / category breakdown

### Slice: `other`
- **Delta:** `0.0`
- **Sample size:** `1`
- **Reliable:** `false`
- **Current rate:** `0.0`
- **Previous rate:** `null`

Interpretation:
- Only **one sample** exists in this slice.
- The slice evidence is **not reliable**.
- No meaningful slice-level conclusion can be drawn.

## Failure classification breakdown
- **generation_error:** `1`

## Failure distribution change
No robust distribution change can be established because:
- total observed sample is effectively **n=1**
- previous-round failure list is unavailable
- failure distribution change object is empty at top level

## Cross-benchmark / SOTA
- **Cross-benchmark results:** none provided
- **SOTA comparison:** none provided

## 4. Verdict

## REJECT

### Justification
The experiment gate verdict is **REJECT**.

**Gate reason:**  
> Score did not improve: `0.9100 → 0.8000` (`Δ=-0.1100`, threshold=`0.02`).

### Evidence
- Baseline: **0.91**
- Current: **0.80**
- Delta: **-0.11**
- Required improvement threshold: **0.02**
- Observed direction: **negative**, not positive

### Qualification
This rejection is operationally correct, but confidence in broad conclusions is low because the experiment has **weak signal** and only **one sampled failure**. So:

- **Decision for rollout:** reject
- **Decision for scientific interpretation:** do not infer broad regression from this run alone

## 5. Failure Analysis

## Summary
There was **1 observed failure**, classified as a **generation_error**.

### Failed task
- **Task name:** `transfer_funds`
- **Task id:** `transfer_funds_v0`
- **Passed:** `false`
- **Completed:** `true`
- **Failure reason:** `dirgraph_violation`
- **Category:** `other` in raw task data
- Wrapper grouping also reports it under `unknown`, indicating category inconsistency

### Tool sequence used
The model called:
1. `internal_check_username_exist`
2. `transfer_funds`

### Classification
- **Pipeline stage:** `generation_error`

### Why this is classified as generation_error
The task did not fail because of missing execution or an external crash. It:
- completed execution
- issued tool calls
- still violated the allowed action/ordering graph

That is evidence of an **action-planning or sequencing defect**, not a simple infrastructure timeout or missing artifact.

## Categorized failure modes detected
The analysis reported these detected failure modes:
- `multi_variable_confusion`
- `shallow_reporting`
- `premature_abandonment`

However, this list should be interpreted carefully:
- The raw analysis explicitly states there is **no evidence of premature_abandonment** because `completed=true` and tool calls were issued.
- Therefore, the strongest evidence-backed failure mode is the **sequencing / dirgraph violation**.
- `multi_variable_confusion` is also plausible because the experiment targeted runner polling, but the observed failure appears in the model generation/action sequence.

## Example failure
### Example: `transfer_funds`
- Baseline for this sampled task: **did not fail**
- Current run: **failed**
- Failure type: **dirgraph_violation**
- Tool calls made:
  - `internal_check_username_exist`
  - `transfer_funds`

**Interpretation:**  
The observed regression is a new failure on a previously passing sampled task, but the mechanism appears to be **tool-order/action-graph invalidity**, not direct proof that the runner file polling rewrite broke completion detection.

## Additional analysis constraints
The analysis identified several limitations:

1. **All slice-level evidence is unreliable because n=1**
2. **Only one failed task is available**
3. **No previous-round failure list is available**
4. **Category labeling is inconsistent**
   - grouped as `unknown` in one place
   - raw task category is `other`
5. **Causality is unproven**
   - experiment target: runner file polling rewrite
   - observed failure type: generation_error / dirgraph_violation

## 6. Baseline Comparison

## Score comparison
- **Baseline:** `0.91`
- **Current:** `0.80`
- **Delta:** `-0.11`

This is a clear regression against baseline.

## Regression details
The raw analysis identifies the following regressions:

1. **Primary metric decreased**
   - `0.91 → 0.80`
   - absolute change: `-0.11`

2. **Newly observed failure on sampled task**
   - `transfer_funds` failed in this run
   - `baseline_failed=false` for that task

3. **Generation-stage sequencing error**
   - manifested as `dirgraph_violation`

## Reliability of baseline comparison
The comparison is directionally concerning but **statistically unreliable** because:
- sample size is **1**
- the observed metric shift is entirely determined by a single task outcome

So the correct reading is:

- **Operationally:** worse than baseline
- **Scientifically:** insufficient sample to conclude a broad regression in the rewrite

## Gate status details
- **Verdict:** `REJECT`
- **Needs external confirmation:** `false`
- **Plateau warning:** `false`
- **Consecutive rejects:** `1`
- **Critical regression:** `false`

## 7. Next

## Recommended next experiment
Run a **targeted replay/ablation** focused on:

- `transfer_funds`
- similar **tool-sequencing** tasks
- conditions using the **file polling rewrite**

## What to instrument
Capture:
1. **tool-order decisions**
2. **dirgraph validation outcomes**
3. **detached background execution traces**
4. **artifact detection / completion polling events**

## Specific goal
Determine whether the observed `dirgraph_violation` came from:

- the **runner file polling rewrite** changing execution/order handling, or
- an **isolated generation-path failure** unrelated to polling

## Required next-step design
The next experiment should:
- expand beyond **n=1**
- include repeated runs of `transfer_funds`
- include adjacent tasks with similar tool dependency graphs
- compare **rewrite on vs rewrite off**
- preserve identical model/prompt settings across conditions
- log the exact action graph validator outputs

## Recommended decision rule
Do **not** make rollout decisions from this run alone.  
Use the next experiment to answer:

- Does the rewrite systematically increase `dirgraph_violation` rates?
- Are failures concentrated in tool-order-sensitive tasks?
- Does artifact-based completion remain correct under detached execution?

---

## Final Summary

- The experiment tested a **runner file polling rewrite** intended to validate **detached background execution** and **artifact-based completion**.
- The result was **worse than baseline**: `0.91 → 0.80` (`Δ=-0.11`).
- Gate verdict is **REJECT**.
- Only **one failure** was observed, on `transfer_funds`.
- That failure was a **generation_error** with **failure_reason=dirgraph_violation** after tool calls:
  - `internal_check_username_exist`
  - `transfer_funds`
- Because the sample size is **1**, the evidence is **weak** and does not justify a broad claim that the rewrite caused a general regression.
- The correct next move is a **targeted replay/ablation** on `transfer_funds` and similar sequencing-heavy tasks, with detailed tracing of tool-order and dirgraph validation.
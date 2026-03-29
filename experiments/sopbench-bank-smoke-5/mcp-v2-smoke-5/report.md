# Experiment Report: mcp-v2-smoke-5

## 1. Hypothesis

**Tested hypothesis:**  
Validate that **MCP v2 end-to-end lifecycle** returns cleanly when using **file-based completion detection** and **auto-reporting** on a **5-task SOPBench smoke slice**.

**Why this was tested:**  
The goal of this run was not only task performance, but also infrastructure validation: confirm that the full MCP v2 lifecycle can execute end-to-end under realistic smoke conditions using **atlas-flow**, **gpt-5.4**, and **right.codes**, and that completion/reporting mechanisms behave correctly. Per the stated approach, a **REJECT with a real score** would still count as infrastructure success if the lifecycle completed cleanly and produced a valid report.

**Operational approach used:**  
- Smoke config was run **unchanged**
- Runtime: **atlas-flow**
- Model: **gpt-5.4**
- Environment: **right.codes**
- Success criterion for infra: valid end-to-end execution and reporting, even if benchmark gate verdict was REJECT

## 2. Modifications

**Exact modifications made:**  
Per the experiment definition, **no benchmark/config changes were introduced to the smoke configuration itself**.

### Config / runtime changes
- **Smoke config:** unchanged
- **Execution stack:** run against **atlas-flow**
- **Model selection:** **gpt-5.4**
- **Execution environment:** **right.codes**
- **Lifecycle/reporting behavior under test:**  
  - **file-based completion detection**
  - **auto-reporting**

### Code changes
- No code changes were provided in the experiment data.
- No prompt edits were provided in the experiment data.
- No task-specific overrides were provided in the experiment data.

### Important constraint on interpretation
Because the experiment bundles:
1. MCP v2 lifecycle behavior,
2. file-based completion detection,
3. auto-reporting,

but the observed failure occurred in task execution graph compliance, this run does **not isolate which subsystem is responsible** for the final score regression.

## 3. Results

## Overall result
- **Score:** 0.80
- **Baseline:** 0.91
- **Delta:** **-0.11**
- **Metric improved:** **false**
- **Signal strength:** **weak**

## Gate result
- **Verdict:** **REJECT**
- **Reason:** Score did not improve: **0.9100 → 0.8000**  
  - **Δ = -0.1100**
  - **threshold = 0.02**
- **Needs external confirmation:** false
- **Plateau warning:** false
- **Consecutive rejects:** 1
- **Critical regression:** false

## Per-category / slice breakdown

### Overall
- **Delta:** -0.11
- **Sample size:** 1
- **Reliable:** false

### Category: other
- **Delta:** 0.00
- **Sample size:** 1
- **Current rate:** 0.00
- **Previous rate:** null
- **Reliable:** false

## Failure counts
- **Total observed failures:** 1
- **Failure classification by pipeline stage:**
  - **generation_error:** 1

## Per-task evidence
Observed failed task:
- **Task:** `transfer_funds`
- **Task ID:** `transfer_funds_v0`
- **Passed:** false
- **Completed:** true
- **Failure reason:** `dirgraph_violation`
- **Pipeline stage:** `generation_error`
- **Tool calls made:**  
  1. `internal_check_username_exist`  
  2. `transfer_funds`

## 4. Verdict

## REJECT

### Justification
This experiment must be **rejected on benchmark performance**.

Evidence:
- Score decreased from **0.91** to **0.80**
- Absolute change was **-0.11**
- This missed the improvement gate and triggered:
  - **REJECT**
  - gate threshold: **0.02**

### Additional interpretation
This was still partially useful as an **infrastructure smoke test**:
- The run completed
- A real score was produced
- Auto-reporting generated analyzable output

However, the benchmark verdict remains **REJECT** because the measured outcome regressed materially.

## 5. Failure Analysis

## Failure summary
There was **1 observed failure**, and it occurred at the **generation_error** stage.

### Failure type
- **Pipeline stage:** `generation_error`
- **Failure reason:** `dirgraph_violation`

### Concrete example
#### `transfer_funds`
- Tool sequence emitted:
  - `internal_check_username_exist`
  - `transfer_funds`
- Outcome:
  - `completed = true`
  - `passed = false`
  - `failure_reason = dirgraph_violation`

### What this means
The model produced a tool-call sequence that **violated the allowed SOP/tool-transition graph** for the task. This is not evidence of:
- retrieval failure,
- missing data,
- grounding failure,
- reporting failure,

but specifically of **graph/ordering noncompliance during task execution**.

## Categorized failures

### A. Generation errors
- **Count:** 1
- **Example:** `transfer_funds`
- **Mechanism:** invalid tool/step transition sequence

### B. Detected failure modes
The analysis flagged these failure modes:
- **multi_variable_confusion**
- **shallow_reporting**
- **premature_abandonment**
- **regression_ignorance**

Of these, the only one directly supported by hard task evidence in this run is the execution-graph issue. The others are diagnostic labels from the analyzer and should be treated cautiously because **n=1**.

### C. Random vs systematic interpretation
- **Random issues reported:**  
  - `"unknown: 1 failure(s) (possibly random)"`
- **Systematic issues from raw analysis:**  
  - Evaluation is **UNRELIABLE** due to total sample size = 1
  - Category reporting is inconsistent:
    - sampled failure top-level category: `unknown`
    - raw task category: `other`
  - Previous-round failure comparison is unavailable
  - The failure appears to be a **tool-graph/ordering compliance problem**

## Reliability caveat
The failure analysis is **underpowered**:
- **sample size = 1**
- no stable estimate of failure rate
- no stable category trend inference
- no reliable lifecycle-level conclusion

## 6. Baseline Comparison

## Score comparison
- **Baseline:** 0.91
- **Current:** 0.80
- **Delta:** **-0.11**

This is a clear regression relative to baseline.

## Regression details
The raw analysis identifies these regressions:
1. **Overall score decreased from 0.91 to 0.80 (-0.11)** on a 1-task round.
2. **`transfer_funds` regressed relative to baseline expectation**
   - `baseline_failed = false`
   - current outcome: `passed = false`
3. Observed failure mode:
   - **generation_error / dirgraph_violation**

## Comparison quality
This baseline comparison is directionally valid but statistically weak:
- **n = 1**
- overall estimate marked **unreliable**
- no prior failure list available for distributional comparison

## Important benchmark caveat
Although the experiment was described as a **5-task smoke slice**, the available result set only contains **1 evaluated sample** in the analysis payload. Therefore:
- the reported benchmark evidence supports only a **1-task observed outcome**
- claims about the full 5-task slice are **not substantiated by the provided data**

## 7. Next

## Recommended next experiment
The next experiment should focus on **isolating and fixing the `transfer_funds` dirgraph constraint handling**.

### Specific next steps
1. **Inspect the allowed SOP/tool-transition graph for `transfer_funds_v0`**
   - Determine exactly which transitions are permitted.
2. **Compare the allowed graph against the emitted sequence**
   - Observed emitted sequence:
     - `internal_check_username_exist → transfer_funds`
3. **Check for a missing required intermediate action**
   - e.g. a required validation, state transition, confirmation step, or argument-state update before `transfer_funds`
4. **Verify whether the violation is due to tool ordering or argument-state constraints**
   - The issue may not be the tool names alone; it may be a required state progression that was skipped.
5. **Run a targeted replay on `transfer_funds`**
   - Reproduce the failure deterministically if possible.
6. **Expand the smoke slice after the fix**
   - Re-run with a larger sample so conclusions are not based on **n=1**

## What the next experiment should investigate
The next run should answer these questions explicitly:
- Is the failure caused by **incorrect dirgraph rules**?
- Is the failure caused by **model tool sequencing behavior**?
- Is the failure caused by **state/argument transition validation**, not simple ordering?
- Does fixing `transfer_funds` eliminate the observed regression?
- After the fix, does MCP v2 still complete cleanly with file-based completion detection and auto-reporting on a **larger, reliable sample**?

## Recommended decision framework for the next run
- **Do not draw lifecycle-level conclusions** from this round.
- First fix the concrete execution-graph issue.
- Then run:
  - targeted replay on `transfer_funds`
  - expanded smoke slice with sample size > 1
- Only after that should lifecycle cleanliness, file completion detection, and auto-reporting be evaluated as validated or not.

## Final Summary

- **Experiment:** `mcp-v2-smoke-5`
- **Hypothesis:** MCP v2 lifecycle should complete cleanly with file-based completion detection and auto-reporting on a smoke slice
- **Actual result:** score **0.80**
- **Baseline:** **0.91**
- **Delta:** **-0.11**
- **Verdict:** **REJECT**
- **Primary failure:** `transfer_funds` failed with **generation_error / dirgraph_violation**
- **Observed tool sequence:** `internal_check_username_exist → transfer_funds`
- **Key limitation:** all conclusions are **unreliable at n=1**
- **Next move:** inspect and fix `transfer_funds_v0` dirgraph handling, replay that task, then rerun an expanded smoke slice
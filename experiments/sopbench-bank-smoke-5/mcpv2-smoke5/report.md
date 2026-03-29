# Experiment Report: `mcpv2-smoke5`

## 1. Hypothesis

**Tested hypothesis:** `baseline control smoke validation`

**What was tested:**  
This experiment was designed as a **control/smoke run**, not a model-improvement run. The stated approach was:

> **No code change; validate end-to-end lifecycle plumbing against 5 representative bank variants.**

**Why this was tested:**  
The purpose was to confirm that the evaluation pipeline, task formation, execution path, and scoring machinery still function correctly across a small but representative set of bank variants before interpreting any later model changes. Because this is a smoke validation, the core question was operational:

- Can the system successfully instantiate and execute evaluation tasks?
- Can it score them correctly?
- Does the reporting pipeline produce analyzable outputs?

This experiment was therefore intended to validate **evaluation integrity**, not improve quality metrics.

---

## 2. Modifications

### Code changes
- **None.**

### Configuration changes
- No intended model or algorithmic changes were reported.
- The run configuration was a **smoke validation** over **5 representative bank variants**.

### Prompt changes
- **None reported.**

### Summary of exact modifications
This was a **no-change control experiment**:
- **Model:** unchanged
- **Inference logic:** unchanged
- **Scoring logic:** unchanged by design
- **Prompts:** unchanged
- **Dataset target:** smoke coverage over 5 bank variants

Because the experiment explicitly made **no code change**, any score movement must be treated as arising from the evaluation/run process unless task-level evidence shows otherwise.

---

## 3. Results

## Headline metrics
- **Experiment score:** `0.00`
- **Baseline score:** `0.91`
- **Delta vs baseline:** `-0.91`

### Improvement status
- **Metric improved:** `false`
- **Signal strength:** `noise`

## Gate result
- **Verdict:** `REJECT`
- **Gate reason:** `Score did not improve: 0.9100 → 0.0000 (Δ=-0.9100, threshold=0.02).`

## Per-category / per-slice breakdown
No valid per-category breakdown is available.

Reported analysis fields were empty:
- **slice_changes:** `{}`
- **failure_distribution_change:** `{}`
- **sampled_failures:** `{}`
- **failure_classification:** `{}`

### Why no breakdown exists
The raw analysis states that:
- **total_tasks = 0**
- **failed_tasks = 0**

Therefore:
- No tasks were executed.
- No category-level analysis can be computed.
- No failure distribution can be compared.
- No slice estimates are statistically or operationally valid.

## Cross-benchmark / SOTA
- **Cross-benchmark results:** none provided
- **SOTA comparison:** none provided

---

## 4. Verdict

# REJECT

## Justification
The official gate verdict is **REJECT** because the reported score declined from **0.91** to **0.00**, a delta of **-0.91**, which is far below the acceptance threshold.

However, the rejection should be interpreted carefully:

- The run executed **zero tasks**.
- A score of **0.00** with **total_tasks=0** is **non-informative**.
- There is **no empirical evidence** of actual model regression.
- The observed delta is more consistent with **evaluation integrity failure**, **empty shard selection**, **data/config loading failure**, **aggregation bug**, or **pipeline abort before task execution**.

So the formal verdict is **REJECT**, but the correct practical interpretation is:

> **Reject the run result, not the model.**

This experiment failed as a valid measurement artifact, not as a demonstrated model-quality regression.

---

## 5. Failure Analysis

## Failure summary
No task-level failures were observed because **no tasks ran**. As a result, failure analysis is limited to **run formation / evaluation pipeline issues** rather than model behavior.

## Detected failure modes
Reported detected failure modes:
- `baseline_drift`
- `shallow_reporting`

Raw analysis additionally lists:
- `premature_abandonment`

## Categorized failure analysis

### A. Evaluation formation failure
**Evidence**
- `total_tasks=0`
- `failed_tasks=0`
- No slices, no examples, no failure classes

**Interpretation**
The experiment did not produce a valid evaluation set or did not execute it. This is the primary failure.

**Impact**
- Score is not estimable
- No category breakdown is possible
- No regression attribution is possible

---

### B. Shallow reporting
**Evidence**
- Empty `slice_changes`
- Empty `sampled_failures`
- Empty `failure_classification`
- Empty `failure_distribution_change` at the top level

**Interpretation**
The reporting layer did not provide enough run diagnostics to determine exactly where the pipeline stopped. The report exposes the symptom (`score=0.0`) but not the operational root cause.

**Impact**
- Prevents root-cause localization
- Makes the score drop appear like model regression when it is not supported by execution evidence

---

### C. Possible baseline drift
**Evidence**
- Detected failure mode includes `baseline_drift`
- Raw analysis explicitly warns not to interpret the `-0.91` delta as regression yet

**Interpretation**
The baseline reference may no longer be directly comparable, or the current run may have been formed under different evaluation conditions. This is not proven, but it is a plausible integrity issue.

**Impact**
- Invalidates naïve baseline comparison
- Requires confirmation of shard selection, data versioning, and scorer setup

---

### D. Possible premature abandonment / pipeline abort
**Evidence**
- Raw analysis includes `premature_abandonment`
- Zero executed tasks is consistent with an abort before dispatch or before task accounting

**Interpretation**
The pipeline may have terminated before any tasks were launched or before completed tasks were registered.

**Impact**
- Produces meaningless aggregate score
- Masks whether the model itself is functioning

---

## Failure examples
There are **no task-level examples** available.

Reason:
- `sampled_failures = {}`
- `failed_tasks = 0`
- `total_tasks = 0`

Therefore, no concrete example prompts, outputs, traces, or error cases exist in this run artifact.

---

## 6. Baseline Comparison

## Numeric comparison
- **Baseline:** `0.91`
- **Current:** `0.00`
- **Absolute delta:** `-0.91`

This is a large apparent regression numerically, but it is **not substantiated by execution evidence**.

## Regression assessment
### Reported regressions
- `regressions: []`

### Reported fixes
- `fixes: []`

### Actual interpretation
There are **no confirmed functional regressions** in task behavior because:
- No tasks were run
- No failures were observed
- No slices were evaluated
- No comparable task-level evidence exists

## Reliability of the comparison
The comparison to baseline is **not reliable**.

Supporting evidence from raw analysis:
- “No analyzable change in failure distribution.”
- “Because no tasks were executed, there is no empirical failure distribution to compare.”
- “The reported score drop from 0.91 to 0.0 is not supported by any task-level observations in this round.”
- “No tasks were executed, so the primary metric is not estimable for this round.”
- “All potential slices would be UNRELIABLE because n=0.”

## Bottom line vs baseline
Formally:
- The run is worse than baseline by **0.91**.

Practically:
- The experiment does **not** demonstrate a real regression against baseline.
- It demonstrates a **measurement failure**.

---

## 7. Next

## Recommended next experiment
The next experiment should investigate **evaluation integrity**, not model quality.

### Immediate next step
**Re-run the same smoke validation with explicit confirmation of non-zero task formation and execution.**

This recommendation is directly supported by the analysis:

> “Do not interpret the -0.91 delta as model regression yet. First verify evaluation integrity and run formation: total_tasks=0 means the current score is non-informative. Check for baseline_drift, empty eval shard selection, data loading/config errors, scorer aggregation bugs, or pipeline abort before task execution. Re-run the smoke validation with a confirmed non-zero task count, then reassess metric and failure slices.”

## Specific investigation checklist
The next experiment should explicitly verify each of the following:

1. **Task formation**
   - Confirm the 5 representative bank variants actually expand into evaluation tasks.
   - Log `total_tasks` before execution.
   - Fail the run early if `total_tasks == 0`.

2. **Eval shard selection**
   - Check for empty shard selection or filtering that drops all tasks.
   - Confirm bank-variant inclusion logic matches expected dataset partitions.

3. **Data loading / config integrity**
   - Validate dataset paths, config keys, and variant mappings.
   - Confirm all required assets are present at runtime.

4. **Pipeline execution**
   - Verify workers actually start and execute tasks.
   - Inspect whether the run aborts before dispatch or result collection.

5. **Scorer aggregation**
   - Confirm the scorer does not silently collapse a no-task run into `0.0`.
   - Distinguish “no data” from “all failed” in reporting.

6. **Baseline comparability**
   - Check whether the baseline was computed on the same task set, same scorer, and same data snapshot.
   - Rule out baseline drift before drawing regression conclusions.

7. **Reporting completeness**
   - Add diagnostics for:
     - formed task count
     - started task count
     - completed task count
     - skipped task count
     - abort reason
     - scorer input cardinality

## Proposed next experiment definition
### Experiment goal
Validate that the smoke pipeline produces a **non-zero executed task count** and a **traceable score** across the same 5 bank variants.

### Success criteria
- `total_tasks > 0`
- Completed task count reported
- Score computed from executed tasks, not default fallback
- Slice breakdown available for at least the top-level bank-variant categories
- If score remains below baseline after valid execution, only then evaluate real regression

### Decision rule for next run
- If `total_tasks == 0`: classify as **infra/eval failure**
- If `total_tasks > 0` and score is still materially below `0.91`: begin true regression analysis
- If `total_tasks > 0` and score is near baseline: treat current run as invalid noise

---

# Final Summary

## Hypothesis
A no-change smoke test was run to validate end-to-end lifecycle plumbing across 5 representative bank variants.

## Modifications
No code, config, or prompt changes were made beyond selecting the smoke-validation setup.

## Results
- Score: `0.00`
- Baseline: `0.91`
- Delta: `-0.91`
- Per-category breakdown: unavailable because **0 tasks executed**

## Verdict
**REJECT** by gate, but this should be interpreted as **invalid run / non-informative measurement**, not confirmed model regression.

## Failure Analysis
Primary issue is **evaluation integrity failure**:
- zero tasks formed/executed
- shallow reporting
- possible baseline drift
- possible premature pipeline abandonment

## Baseline Comparison
The numerical regression is large, but it is **not credible evidence** of actual quality degradation because the run contains **no executed tasks**.

## Next
Re-run the same smoke validation with strict checks for:
- non-zero task count
- correct shard selection
- data/config integrity
- scorer aggregation correctness
- pipeline abort diagnostics
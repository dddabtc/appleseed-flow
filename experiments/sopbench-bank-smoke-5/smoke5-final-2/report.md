# Experiment Report: `smoke5-final-2`

## 1. Hypothesis

**Tested hypothesis:**  
Validate that the **MCP lifecycle completes correctly against the atlas-flow artifact layout**.

**Why this was tested:**  
The stated approach was to **run the full lifecycle after a runner artifact path fix**. The intent was to verify that correcting artifact-path handling would allow the MCP lifecycle to execute successfully end-to-end under the atlas-flow layout.

**Expected outcome:**  
If the artifact path fix resolved the lifecycle issue, the run should have produced:
- a non-empty evaluated task set,
- a score at or above baseline,
- and enough task/failure data to confirm lifecycle completion and identify any remaining stage-specific issues.

That did **not** occur in this run.

---

## 2. Modifications

## Exact changes made

From the experiment record, the only explicit modification documented was:

- **Runner artifact path fix**
  - Context: to support the **atlas-flow artifact layout**
  - Intended effect: enable the **full MCP lifecycle** to execute successfully

## What is *not* documented

The provided experiment data does **not** include:
- specific code diffs,
- config key changes,
- prompt changes,
- file names,
- commit hashes,
- command-line changes,
- environment changes.

Therefore, the exact implementation details of the modification cannot be audited from this record alone.

## Evidence-based summary of modifications

Documented:
- `approach`: **"Run full lifecycle after runner artifact path fix."**

Not documented:
- exact code/config/prompt deltas

Because the report must remain evidence-driven, no additional implementation details can be asserted.

---

## 3. Results

## Headline metrics

- **Experiment:** `smoke5-final-2`
- **Score:** `0.80`
- **Baseline:** `0.91`
- **Delta vs baseline:** `-0.11`

Computed comparison:
- `0.80 - 0.91 = -0.11`

## Improvement status

- **Metric improved:** `false`
- **Signal strength:** `noise`

## Sample/evaluation validity

This run is **not evaluable** for substantive performance conclusions because:

- **total_tasks = 0**  
  This is explicitly called out in the analysis narrative:
  - “**total_tasks=0 means there is no evaluable sample behind the score**”

Consequences:
- no validated task population,
- no per-category counts,
- no failed examples,
- no stage classification,
- no meaningful statistical interpretation.

## Per-category breakdown

No per-category results were reported.

Available data:
- `slice_changes`: `{}`
- `failure_distribution_change`: `{}`
- `category_comparison_possible`: `false`

So the per-category breakdown is:

| Category | Current | Baseline | Delta |
|---|---:|---:|---:|
| Not available | — | — | — |

## Cross-benchmark / SOTA

- **Cross-benchmark results:** none (`[]`)
- **SOTA comparison:** none (`null`)

---

## 4. Verdict

## REJECT

### Justification

The gate verdict is explicitly:

- **Verdict:** `REJECT`
- **Reason:** `Score did not improve: 0.9100 → 0.8000 (Δ=-0.1100, threshold=0.02).`

### Additional justification from the evidence

This experiment should be rejected for **two independent reasons**:

1. **Headline metric regressed**
   - Baseline: `0.91`
   - Current: `0.80`
   - Delta: `-0.11`
   - This is a clear regression relative to the acceptance threshold.

2. **Run is not evaluable**
   - `total_tasks=0`
   - A score was reported despite zero evaluable tasks.
   - That blocks any trustworthy interpretation of the reported metric.

### Practical interpretation

This is not a valid success case for the hypothesis. The experiment did **not** provide evidence that the MCP lifecycle completed correctly against atlas-flow artifact layout. Instead, it produced a lower score and no task sample to support the measurement.

---

## 5. Failure Analysis

## Failure summary

The analysis identifies the following detected failure modes:

- `shallow_reporting`
- `regression_ignorance`
- `premature_abandonment`

The raw analysis also lists:
- `baseline_drift`

## Categorized failures

### A. Evaluation/pipeline integrity failure

**Category:** Evaluation accounting / pipeline validity

**Evidence:**
- “**No evaluable tasks were run (total_tasks=0), preventing statistical interpretation.**”
- “**A score was reported despite n=0, indicating possible evaluation/accounting or baseline comparability issues.**”

**Interpretation:**  
The most important failure in this run is not model quality; it is **evaluation validity**. The pipeline appears to have generated a numeric score even though no tasks were actually evaluated.

**Example from run:**  
- Reported score: `0.80`
- Evaluated tasks: `0`

That combination is internally suspect and should be treated as a pipeline or accounting problem until proven otherwise.

---

### B. Reporting failure

**Category:** Shallow reporting / insufficient observability

**Evidence:**
- `slice_changes`: `{}`
- `sampled_failures`: `{}`
- `failure_classification`: `{}`
- “**No per-category slices were reported**”
- “**No failed-task samples were provided**”

**Interpretation:**  
The run lacks the diagnostics needed to understand where the lifecycle failed:
- no category-level performance,
- no failed examples,
- no stage-level localization.

**Example from run:**  
There are **zero failure examples** attached, so there is nothing concrete to inspect for artifact resolution, lifecycle stage transitions, or output validation.

---

### C. Regression handling failure

**Category:** Regression awareness

**Evidence:**
- Headline metric moved from `0.91` to `0.80`
- `metric_improved: false`
- failure mode listed: `regression_ignorance`

**Interpretation:**  
The run regressed materially, but the absence of diagnostic data prevents attribution. The process failure here is not simply that a regression occurred, but that it was produced in a way that cannot be investigated.

**Example from run:**  
- Regression magnitude: `-0.11`
- Failed tasks current: `0`
- Failed task samples: none

So the regression exists numerically, but there is no corresponding failure corpus to analyze.

---

### D. Premature experiment termination / non-completion

**Category:** Premature abandonment

**Evidence:**
- detected failure mode: `premature_abandonment`
- full lifecycle validation was the stated goal
- no tasks were evaluated

**Interpretation:**  
Given the hypothesis, a successful run should have exercised the lifecycle and yielded task outputs. The absence of any evaluable tasks strongly suggests the run did not reach a valid completion state.

**Example from run:**  
- Intended: validate lifecycle completion
- Actual: `total_tasks=0`

That is consistent with a run that ended before producing measurable evaluation artifacts.

---

## Failure examples

There are **no sampled failures available** in the provided data:

- `sampled_failures = {}`
- `failure_classification = {}`

Therefore, no task-level examples can be quoted or classified further.

---

## 6. Baseline Comparison

## Score comparison

| Metric | Baseline | Current | Delta |
|---|---:|---:|---:|
| Primary score | 0.91 | 0.80 | -0.11 |

## Direction

- **Direction:** regressed

This is explicitly stated in the raw analysis:
- `"direction": "regressed"`

## Regressions

Documented regression:
- “**Primary metric regressed by 0.10999999999999999 from baseline (0.91 -> 0.8), but the run has n=0 so the regression is not attributable to any validated task population.**”

## What can and cannot be concluded vs baseline

### Can conclude
- The reported headline score is **0.11 lower** than baseline.
- The experiment **fails the gate**.
- The run is **not comparable enough for product conclusions** because there were zero evaluable tasks.

### Cannot conclude
- That the artifact path fix harmed real task performance
- That atlas-flow layout is incompatible
- That the MCP lifecycle logic regressed functionally
- Which stage or category regressed

Those conclusions are blocked because the run has:
- no tasks,
- no slices,
- no failure examples,
- no previous failure distribution details for change analysis.

## Consecutive rejection context

- **Consecutive rejects:** `9`

This indicates the experiment is part of an ongoing unsuccessful sequence, but this specific run still lacks the evidence needed to diagnose whether the issue is model behavior, environment setup, artifact layout, or evaluation plumbing.

---

## 7. Next

## Recommended next experiment

The analysis gives a concrete next move:

> **Do not draw product or pipeline conclusions from this round. The headline metric dropped by 0.11 (0.91 -> 0.8), but total_tasks=0 means there is no evaluable sample behind the score, no slice counts, and no failed examples to localize cause. First, verify the evaluation pipeline and score computation for smoke5-final-2, especially whether atlas-flow artifact layout produced an empty task set or mis-scored run. Then rerun with a non-zero task count and collect per-category breakdowns and failure examples so stage classification and regression analysis are possible.**

## Specific next investigation steps

### 1. Verify evaluation pipeline integrity
Check why a score of `0.80` was emitted when `total_tasks=0`.

This should include:
- task discovery under atlas-flow artifact layout,
- artifact path resolution after the runner fix,
- score computation guardrails for empty runs,
- whether empty task sets are being treated as successful or partially scored runs.

### 2. Confirm artifact layout compatibility
Validate that atlas-flow artifacts are actually being found and consumed.

Minimum checks:
- expected artifact directory exists,
- runner points to the correct path,
- artifact enumerator returns non-zero tasks,
- downstream evaluator receives those tasks.

### 3. Add run-level invariants
Before rerunning, add hard validation such as:
- fail run if `total_tasks == 0`,
- fail run if score is computed with no evaluated tasks,
- emit explicit warnings for empty slice tables or missing failures.

### 4. Rerun with a non-zero sample
The next experiment must produce:
- `total_tasks > 0`
- per-category slice counts
- failed example samples
- stage-level failure attribution

Without those, the hypothesis remains untested.

### 5. Compare only after valid sample collection
Once a valid rerun exists, compare:
- primary score vs `0.91` baseline,
- category deltas,
- failure distribution shifts,
- whether lifecycle completion errors decrease.

---

# Final Summary

## Outcome
- **Experiment:** `smoke5-final-2`
- **Hypothesis:** validate MCP lifecycle against atlas-flow artifact layout
- **Result:** **REJECT**

## Key evidence
- Score dropped from **0.91** to **0.80**
- Delta was **-0.11**
- **total_tasks=0**
- No per-category breakdown
- No failure examples
- No valid basis for causal analysis

## Bottom line
This run does **not** validate the hypothesis. The primary issue is not just the lower score; it is that the evaluation appears to have produced a metric with **zero evaluable tasks**. The next experiment should focus on **evaluation pipeline verification and artifact-path/task-discovery correctness** before any further product-level conclusions are attempted.
# Experiment Report: smoke5-subagent-smoke

## 1. Hypothesis

**Hypothesis tested:** The per-task reconstruction fix would allow the full task lifecycle to complete correctly in the smoke benchmark, specifically ensuring that **analysis**, **gate**, and **finalize** stages complete even when the benchmark outcome is a rejection.

**Why this was tested:** Prior behavior appears to have risked incomplete lifecycle handling on rejected runs. This experiment was intended to validate that the system can run the smoke benchmark end-to-end and still produce complete post-run artifacts even when the final quality gate rejects the result.

**Concrete success criterion:** Successful end-to-end execution with lifecycle completion after the reconstruction fix, without introducing benchmark regressions.

---

## 2. Modifications

### Intended change
The experiment targeted a **per-task reconstruction fix** intended to preserve lifecycle continuity through:
- analysis
- gate
- finalize

even when the experiment is ultimately rejected.

### Exact modifications evidenced by the run
The provided data confirms the **approach**:
- “Run smoke benchmark end-to-end and ensure analysis/gate/finalize complete even on reject.”

### What is not evidenced
The dataset does **not** include a code diff, configuration patch, or prompt text. Therefore, the exact implementation details cannot be verified from the available evidence.

### Changes that can be stated rigorously
From the experiment metadata, the modification scope was:
- **Code/runtime behavior:** per-task reconstruction behavior was changed.
- **Execution objective:** preserve completion of downstream lifecycle stages on rejected runs.
- **No explicit config changes provided.**
- **No explicit prompt changes provided.**

Because no patch content is included, any more specific claim about code, config, or prompt changes would be unsupported.

---

## 3. Results

## Overall score
- **Current score:** 0.80
- **Baseline score:** 0.91
- **Delta:** **-0.11**

This is a decline of 0.11 relative to baseline.

## Gate outcome
- **Verdict:** REJECT
- **Reason:** “Score did not improve: 0.9100 → 0.8000 (Δ=-0.1100, threshold=0.02).”
- **Needs external confirmation:** false
- **Plateau warning:** true
- **Consecutive rejects:** 13
- **Critical regression:** false

## Per-category / per-slice breakdown

### Slice: None
- **Delta:** 0.0
- **Sample size:** 4
- **Reliable:** false
- **Current rate:** 1.0
- **Previous rate:** 1.0

Interpretation:
- The non-failure slice remained unchanged at 100% success on 4 examples.
- This slice is explicitly marked **unreliable** due to low sample size.

### Slice: dag_violation
- **Delta:** 0.0
- **Sample size:** 1
- **Reliable:** false
- **Current rate:** 0.0
- **Previous rate:** 0.0

Interpretation:
- The DAG-violation slice showed no improvement.
- The only sampled case in this slice still failed.
- This slice is also **unreliable** due to sample size of 1.

## Failure distribution change
- **dag_violation**
  - Previous: 1
  - Current: 1
  - Delta: 0

Interpretation:
- The failure count in the observed category did not improve.
- The current run still contains one DAG-related failure, same as the baseline comparison available here.

## Failure classification
- **generation_error:** 1

## Signal strength
- **weak**

This is important: the observed score drop is real numerically, but the run contains only **5 total tasks**, so the evidence is not strong enough to claim a broad regression in behavior.

---

## 4. Verdict

## REJECT

### Justification
The run is rejected for benchmark performance reasons.

Evidence:
- Score declined from **0.91** to **0.80**
- Absolute delta: **-0.11**
- Gate threshold referenced: **0.02**
- Official gate reason: **“Score did not improve.”**

### Why this is a rejection rather than explore
Although the experiment appears to have achieved the intended **lifecycle completion** objective operationally—because analysis and gate outputs exist and finalize evidently completed enough to produce this record—the benchmark result itself did not improve, and the gate explicitly rejected it.

### Why this is not an acceptance
Acceptance would require at minimum:
- no material score regression, or
- strong evidence that the targeted fix solved the intended issue without harming benchmark quality.

Neither condition is met:
- score worsened by **0.11**
- the only observed failure remains unresolved
- there is no category-level improvement

---

## 5. Failure Analysis

## Failure summary
There was **1 observed failure**, classified as:
- **Category:** dag_violation
- **Pipeline stage:** generation_error

## Sampled failure example

### transfer_funds_v0
- **Task name:** transfer_funds_v0
- **Passed:** false
- **Completed:** true
- **Failure reason:** dirgraph_violation
- **Category:** dag_violation
- **Pipeline stage:** generation_error
- **Tool calls made:** []
- **Notes:** “Only one side of the required dual-username prerequisite was checked, causing DAG failure despite successful transfer.”

## Failure interpretation
This failure is structurally important because:
1. The task **completed functionally**.
2. It still **failed DAG validation**.
3. The failure was caused by incomplete prerequisite execution structure, not by inability to finish the main action.

This means the system can reach task completion while still violating required execution logic. That directly suggests the reconstruction/lifecycle fix did **not** ensure robust preservation of all prerequisite branches for this task type.

## Categorized failure modes detected
The analysis reported these detected failure modes:
- baseline_drift
- shallow_reporting
- regression_ignorance
- premature_abandonment

The raw analysis also reported:
- multi_variable_confusion
- shallow_reporting

Because these labels are analysis-generated and not all are reconciled in the top-level summary, the most evidence-grounded operational failure remains:

### Primary evidenced failure mode
- **Generation-stage structural omission**
  - The run executed the transfer but checked only one of two required usernames.
  - Result: **completed task + DAG violation**.

## Random vs systematic
### Random issues
- “dag_violation: 1 failure(s) (possibly random)”

### Systematic concerns from raw analysis
- All slices are unreliable due to small sample sizes:
  - None: n=4
  - dag_violation: n=1
- The single observed failure indicates lifecycle/compliance logic is still not robust.
- No evidence of category-level improvement or regression because both category deltas are 0.0.

Given the small sample size, the data does **not** prove a broad systematic regression. However, it does provide a concrete unresolved failure mode in DAG-sensitive execution.

---

## 6. Baseline Comparison

## Score comparison
- **Baseline:** 0.91
- **Current:** 0.80
- **Delta:** **-0.11**

### Practical interpretation
The raw analysis states this corresponds to roughly a **one-task swing** in a run of only **5 tasks**. That means:
- the numerical drop is real,
- but confidence in broad generalization is low.

## Category comparison
- **Previous failures:** 1
- **Current failures:** 1
- **Regressions identified:** none
- **Fixes identified:** none
- **Net change:** no change in failure count or named regression/fix set

## Per-slice baseline comparison
### None slice
- Previous rate: 1.0
- Current rate: 1.0
- Delta: 0.0

### dag_violation slice
- Previous rate: 0.0
- Current rate: 0.0
- Delta: 0.0

## Regression assessment
There is **no named category-level regression** in the provided analysis, but there is still a **worse overall score**:
- benchmark score regressed by **0.11**
- failure distribution remained effectively unchanged
- the same DAG-sensitive failure pattern persisted

So the most defensible statement is:

> The experiment produced a worse overall benchmark score than baseline, but the dataset does not show a new broad failure category. Instead, it shows persistence of the same unresolved DAG-violation failure pattern under a very small sample size.

---

## 7. Next

## Recommended next experiment
Run a **focused validation experiment** centered on DAG-sensitive transfer tasks, specifically `transfer_funds`-style cases requiring **dual-username prerequisite verification**.

### Concrete next hypothesis
If generation explicitly enforces verification of **both required usernames before transfer execution**, then the remaining DAG violation on `transfer_funds_v0` will be eliminated without affecting lifecycle completion.

### Exact next target
The provided recommendation is explicit:
- “Target the generation_error on transfer_funds_v0 by enforcing explicit dual-username prerequisite verification before transfer execution.”

### Why this should be next
Because the current run shows:
- only **one observed failure**
- that failure is concrete and reproducible in type
- it occurs in a structurally sensitive DAG-compliance case
- the current experiment does not provide evidence of broader regression due to small n

### Specific next experiment design
1. **Keep the per-task reconstruction fix in place** to preserve lifecycle completion.
2. **Add explicit prerequisite enforcement** for transfer tasks:
   - verify username A
   - verify username B
   - only then execute transfer
3. **Build a targeted validation set** with many DAG-sensitive tasks, not just 1:
   - especially `transfer_funds` variants
   - include cases where both prerequisites must be independently satisfied
4. **Measure separately**:
   - lifecycle completion rate
   - DAG validation pass rate
   - overall task success rate
5. **Do not infer broad regression from this run alone**, because:
   - total n = 5
   - all slices have n < 30
   - signal strength is explicitly **weak**

### Decision for the next step
- **Next experiment type:** EXPLORE
- **Focus:** isolate and fix the `generation_error` causing DAG violation while preserving the intended lifecycle-completion behavior

---

## Final Summary

### What was tested
A per-task reconstruction fix intended to ensure end-to-end lifecycle completion, including analysis/gate/finalize, even on rejected benchmark runs.

### What changed
The run targeted per-task reconstruction behavior. No exact code/config/prompt diff was provided.

### What happened
- Score fell from **0.91** to **0.80** (**Δ=-0.11**)
- Gate verdict was **REJECT**
- There was **1 failure**, in `transfer_funds_v0`
- Failure type: **generation_error → dag_violation**
- Root cause: only one of two required username checks was performed before transfer

### Bottom line
The experiment appears operationally successful in producing a complete rejected-run lifecycle record, but it **failed the benchmark gate** and did **not** resolve the known DAG-sensitive transfer prerequisite issue. The correct next move is a focused experiment on explicit dual-username prerequisite enforcement in transfer workflows.
# Experiment Report: Exp-filepoll-smoke-one

## 1. Hypothesis — what was tested and why

**Experiment name:** `Exp-filepoll-smoke-one`

**Hypothesis tested:** `two-mode runner validation`

**Intended approach:** `exit first, fallback to files only if needed`

This experiment appears to test whether a **two-mode runner strategy** is valid:
1. **Primary mode:** detect completion via process exit first
2. **Fallback mode:** consult file-based polling only when exit-based completion is insufficient

The rationale for this design is typically to reduce unnecessary file polling, simplify control flow, and rely on the more direct completion signal first, while preserving a fallback path for cases where exit status alone is inadequate.

However, although that is the stated hypothesis, the reported evaluation data does **not provide usable empirical evidence** that the two-mode runner was successfully validated, because the experiment was effectively evaluated on **zero tasks**.

---

## 2. Modifications — exact changes made (code, config, prompts)

### Reported modification / strategy change
The only explicit modification provided in the experiment data is:

- **Approach:** `exit first, fallback to files only if needed`

This implies a behavioral or implementation change in runner orchestration:

- Prioritize **exit-based completion detection**
- Only use **file-based polling** as a fallback path

### What can be stated exactly
From the supplied data, the exact known change is limited to the above strategy statement. No further implementation detail was provided for:

- code diffs
- configuration changes
- prompt changes
- threshold changes
- timeout changes
- runner state-machine changes
- file polling intervals
- fallback trigger criteria

### Missing detail
Because no patch, config fragment, or prompt text was included, the following cannot be verified:

- which files were read during fallback
- how “if needed” was operationalized
- whether exit-first changed success criteria or only completion detection
- whether the metric computation path was also modified

So the **precise modification record is incomplete**. The report can only assert the runner strategy change exactly as stated.

---

## 3. Results — scores, deltas, per-category breakdown

## Headline metrics

- **Experiment score:** `1.00`
- **Baseline score:** `0.91`
- **Absolute delta:** `+0.09`  
  More precisely from raw data: `0.08999999999999997`

### Improvement relative to gate threshold
- **Gate improvement threshold:** `0.02`
- **Observed delta:** `+0.09`
- The arithmetic improvement exceeds threshold by `+0.07`

## Metric interpretation

The raw metric indicates:
- `metric_improved: true`

But the analysis explicitly states the signal strength is:

- **Signal strength:** `noise`

This is because the experiment had **no evaluable sample**:
- **total_tasks = 0** (stated in analysis narrative)

That makes the reported perfect score of `1.00` **non-evidential**.

## Per-category / slice breakdown

### Slice changes
- **slice_changes:** `{}`

No category-level or slice-level results were reported.

### Failure distribution change
Reported as empty / non-comparable:

- `failure_distribution_change: {}`
- In raw analysis:
  - `current_failures: 0`
  - `previous_failures: null`
  - `regressions: []`
  - `fixes: []`

### Per-stage counts
From the raw analysis:

- retrieval_miss: `0`
- retrieval_noise: `0`
- generation_error: `0`
- data_gap: `0`
- grounding_failure: `0`

These zeros do **not** demonstrate robustness, because they arise in the context of **zero total tasks**.

## Cross-benchmark and SOTA
- **cross_benchmark:** `[]`
- **sota:** `null`

So there is:
- no cross-benchmark confirmation
- no state-of-the-art comparison
- no external benchmark triangulation

---

## 4. Verdict — ACCEPT / REJECT / EXPLORE with justification

## Verdict: EXPLORE

### Why not ACCEPT
Despite the numeric increase from `0.91` to `1.00`, this experiment should **not** be accepted as validation of the hypothesis, for the following specific reasons:

1. **Zero-task evaluation**
   - The analysis explicitly says the score increase should **not** be treated as validated improvement because `total_tasks=0`.
   - A score computed on an empty evaluation set is not meaningful evidence.

2. **No slice-level evidence**
   - `slice_changes` is empty.
   - There is no category-level support showing where or how the approach helps.

3. **No failure evidence**
   - No sampled failures were available.
   - No failure distribution can be compared to baseline or prior runs.

4. **External review is required**
   - Gate verdict is `PENDING_REVIEW`
   - `needs_external_confirmation: true`

5. **Possible evaluation/reporting issue**
   - The raw analysis explicitly flags:
     - “a perfect current score with zero total tasks suggests the metric may be undefined, defaulted, or computed on an empty set.”

### Why EXPLORE is the correct classification
This is not a clean REJECT because:
- the intended approach may still be worthwhile
- there is no demonstrated regression
- the numeric result is directionally positive

But it is also not acceptable evidence for ACCEPT. Therefore the appropriate status is:

- **EXPLORE**: rerun under valid evaluation conditions before making a claim.

---

## 5. Failure Analysis — categorized failures with examples

## Summary
The experiment does **not** contain empirical task failures to analyze because:
- `total_tasks = 0`
- `sampled_failures = {}`
- `failure_classification = {}`

Therefore, there are **no observed example failures** from actual evaluation items.

However, the analysis does identify **experiment-level failure modes** and reporting issues.

## Categorized failure modes

### A. Multi-variable confusion
**Detected failure mode:** `multi_variable_confusion`

**Interpretation:**  
The experiment attempts to infer validation of the “two-mode runner” from a changed aggregate score, but the evaluation setup itself is invalid due to zero tasks. That means any observed metric movement may be caused by:
- metric default behavior on empty inputs
- reporting pipeline behavior
- non-comparable evaluation conditions

**Concrete evidence:**
- score changed from `0.91` to `1.00`
- `total_tasks = 0`
- no slices, no failures, no category evidence

**Why this matters:**  
The experiment cannot isolate the effect of the runner change from the effect of an invalid or empty evaluation.

---

### B. Weak-judge / metric overfitting risk
**Detected failure mode:** `weak_judge_overfitting`

This appears in the structured analysis summary. The raw analysis also suggests the score may be:
- undefined
- defaulted
- computed on an empty set

**Concrete evidence:**
- perfect score `1.00`
- zero evaluated tasks
- no corroborating benchmark evidence
- no sampled failures
- no cross-benchmark support

**Why this matters:**  
A metric pipeline that emits a perfect score on empty data can create false positives and incorrectly reward changes that were never actually tested.

---

### C. Shallow reporting
**Detected failure mode:** `shallow_reporting`

**Concrete evidence:**
- No per-category breakdown
- No task count table
- No example tasks
- No failed examples
- No code/config diff
- No benchmark slices
- No external confirmation despite gate requirement

**Why this matters:**  
The report lacks enough granularity to determine whether the system behavior changed at all.

---

### D. Premature abandonment
The raw analysis lists:
- `premature_abandonment`

This likely refers to drawing conclusions too early from incomplete evidence.

**Concrete evidence:**
- arithmetic improvement exceeds threshold
- but evidentiary support is absent because `n=0`

**Why this matters:**  
The experiment should not be used to validate the runner strategy until the evaluation pipeline is fixed and rerun.

---

## Failure distribution analysis

### Current round failures
- **Observed failed tasks:** `0`

### Previous round failures
- **Previous failures:** `N/A` / `null`

### Regressions
- `[]`

### Fixes
- `[]`

### Important caveat
The absence of regressions and failures here is **not positive evidence**. It is simply a consequence of having no evaluated tasks.

---

## 6. Baseline Comparison — score vs baseline, regressions

## Score comparison
- **Baseline:** `0.91`
- **Current:** `1.00`
- **Delta:** `+0.09`

This is a straightforward arithmetic increase.

## Whether the improvement is validated
It is **not validated**.

### Evidence:
- `signal_strength: noise`
- recommendation explicitly says not to treat the increase as validated improvement
- total evaluable sample is zero

## Regressions vs baseline
- **Reported regressions:** `[]`
- **Critical regression:** `false`

There are no documented regressions relative to baseline. But again, that is not strong evidence of improvement, because there was no actual sample to compare.

## Category-level baseline comparison
Not available.

- No slice-level baseline deltas
- No category-level wins
- No category-level losses
- No reliability estimates

## Gate comparison
- **Gate verdict:** `PENDING_REVIEW`
- **Reason:** `Score improved: 0.9100 → 1.0000 (Δ=+0.0900, threshold=0.02). §20: Requires external confirmation before ACCEPT.`

This means:
- the metric movement is large enough to trigger interest
- but governance rules correctly prevent auto-acceptance

## Bottom line vs baseline
- Numerically better: **yes**
- Statistically/evidentially better: **no**
- Safe to claim validation: **no**

---

## 7. Next — what should the next experiment investigate

## Immediate next experiment
The next experiment should **rerun the same hypothesis on a valid, non-empty evaluation set**.

### Required actions
1. **Fix task-count recording**
   - Ensure `total_tasks` is recorded correctly.
   - Block score publication if `total_tasks = 0`.

2. **Rerun on non-empty eval data**
   - The current analysis recommends a non-empty evaluation set.
   - This is mandatory before any claim about two-mode runner validation.

3. **Collect enough samples per key slice**
   - Target: `n >= 30 per slice` as explicitly recommended in the analysis.

4. **Report per-slice outcomes**
   - At minimum, break out results by:
     - exit-first succeeded without fallback
     - fallback-to-files invoked
     - disagreement between exit signal and file signal
     - timeout / incomplete completion states

5. **Verify metric semantics on empty sets**
   - Add a guardrail so empty-set evaluation returns:
     - invalid / null / error
     - not `1.00`

6. **Add external confirmation**
   - Required by gate before ACCEPT.

## Recommended follow-up experiment design

### Experiment A: validation rerun
Keep the same change:
- `exit first, fallback to files only if needed`

But run it on:
- a valid non-empty benchmark
- enough examples for all operational slices

### Experiment B: instrumentation check
Specifically test evaluation integrity:
- confirm task ingestion count
- confirm completion event logging
- confirm fallback-path activation rate
- confirm score calculator behavior when no tasks are present

### Experiment C: ablation
Compare:
1. exit-first only
2. files-only polling
3. exit-first with file fallback

This would isolate whether the two-mode runner provides value beyond either single-mode alternative.

## Success criteria for the next run
A future run should only be considered evidence-bearing if it includes:

- `total_tasks > 0`
- per-slice counts
- enough examples per slice (`n >= 30`)
- stable metric behavior
- no empty-eval scoring artifact
- external confirmation if gate requires it

---

# Final Conclusion

`Exp-filepoll-smoke-one` reports a score increase from **0.91** to **1.00** (`+0.09`), which exceeds the nominal improvement threshold of `0.02`. However, this result is **not valid evidence** for the hypothesis because the evaluation contains **zero tasks**, no slice-level data, no sampled failures, and no external confirmation.

## Final decision: EXPLORE

The approach `exit first, fallback to files only if needed` remains worth testing, but this run does **not** validate it. The next step is a rerun on a non-empty evaluation set with proper task-count accounting, per-slice reporting, and explicit instrumentation of the two-mode runner behavior.
# Experiment Report: `clean-smoke`

## 1. Hypothesis

**Tested hypothesis:** Increasing the per-task execution timeout for `sopbench-bank-smoke-5` would reduce **false failures** caused by:
- MCP v2 startup latency,
- tool handshake overhead,
- transient network jitter,

thereby improving overall benchmark performance on the 5-task smoke suite.

**Why this was tested:**  
The benchmark is small and potentially sensitive to fixed startup overheads. If tasks were failing because they were cut off too early rather than because of true task-generation or execution errors, doubling the timeout should reduce timeout-related failures and increase pass rate.

---

## 2. Modifications

### Intended change
The experiment plan called for a **benchmark-local config-only change**:

- Target benchmark: `sopbench-bank-smoke-5`
- Change: **double the per-task timeout**
- Scope: **only this benchmark**
- Explicitly unchanged:
  - retries
  - prompts
  - model
  - tool selection
  - parallelism
  - sampling parameters

### Exact modification class
This was a **runner/benchmark config change**, not a prompt or code-path change.

### Planned concrete form
The implementation plan specified changing the timeout from a prior value such as `60` to `120` seconds using the repository’s existing timeout field, for example:

```yaml
runner:
  timeout_seconds: 120
```

### Evidence limitation
The provided experiment record does **not include the actual diff, file path, or resolved runtime config**, so the report can only state with confidence that the experiment was **intended** to isolate a timeout increase. It cannot independently verify:
- the exact config file modified,
- the exact old/new timeout values,
- whether any other variable changed.

This limitation matters because the analysis itself flags **multi-variable confusion** as a detected failure mode.

---

## 3. Results

## Overall score
- **Baseline:** 0.91
- **Current experiment:** 0.80
- **Absolute delta:** **-0.11**

This is a regression of 11 percentage points.

## Gate result
- **Verdict:** `REJECT`
- **Reason:** Score did not improve: **0.9100 → 0.8000** with **Δ = -0.1100**
- Threshold mentioned in gate reason: **0.02**

## Metric improvement status
- **metric_improved:** `false`

## Signal quality
- **Signal strength:** `weak`

## Sample size
The evidence is based on **n = 1** for the observed slice:
- `other`: sample size **1**, reliable **false**

So although the measured score dropped, this single run is **not sufficient for stable causal inference**.

## Per-category / per-slice breakdown
Only one slice is reported:

| Slice | Current rate | Previous rate | Delta | Sample size | Reliable |
|---|---:|---:|---:|---:|---|
| other | 0.0 | null | 0.0 | 1 | false |

This breakdown is not informative because:
- there is only one sample,
- previous rate is unavailable,
- reliability is explicitly false.

## Failure distribution
- No meaningful distributional shift is established.
- `failure_distribution_change` is effectively empty at top level.
- The raw analysis states no prior-round failure inventory was available for rigorous category comparison.

---

## 4. Verdict

# REJECT

### Justification
This experiment should be **rejected** in its current form for two separate reasons:

1. **Observed performance regressed**
   - Score fell from **0.91** to **0.80**
   - Absolute change: **-0.11**

2. **The observed failure does not support the hypothesis**
   - The only sampled failure was a **`dirgraph_violation`**
   - That is a **generation/planning constraint error**
   - It is **not** a timeout, startup, handshake, or network failure

### Important nuance
This is a **reject as evidence for the hypothesis**, not necessarily proof that longer timeouts are harmful. The sample is too small to conclude the timeout increase hurts performance. But based on the available data, the experiment did **not validate** the timeout hypothesis and produced a worse measured score.

---

## 5. Failure Analysis

## Observed failure count and type
Exactly one failure is documented in the sampled results.

### Failure classification
- **Pipeline stage:** `generation_error`
- **Failure reason:** `dirgraph_violation`
- **Category:** `other`

### Concrete failed task
- **Task name:** `transfer_funds`
- **Task ID:** `transfer_funds_v0`
- **Passed:** `false`
- **Completed:** `true`

This is important: the task **completed**, so it was not terminated by timeout.

### Tool-call trajectory
The failed run made these tool calls:
1. `internal_check_username_exist`
2. `transfer_funds`

This shows:
- tools were successfully invoked,
- the system progressed into task execution,
- the failure happened after successful tool interaction.

### Why this contradicts the hypothesis
The hypothesis predicted reduction in failures caused by:
- timeout,
- MCP startup delay,
- tool handshake delay,
- network jitter.

But the observed failure was:
- **not a timeout**
- **not a startup failure**
- **not a handshake failure**
- **not a network error**

Instead, it was a **structural/trajectory violation**: `dirgraph_violation`.

### Example failure record
Observed example from the provided data:

| Task | Outcome | Failure reason | Tool calls | Interpretation |
|---|---|---|---|---|
| `transfer_funds` | failed | `dirgraph_violation` | `internal_check_username_exist`, `transfer_funds` | generation/planning error after successful tool usage |

## Detected failure-mode flags from analysis
The analysis surfaced several methodological concerns:
- `multi_variable_confusion`
- `shallow_reporting`
- `baseline_drift`
- `weak_judge_overfitting`
- `premature_abandonment`
- `plateau_blindness`
- `regression_ignorance`

Not all of these are strongly evidenced, but they indicate the current experiment readout is methodologically weak.

## Random vs systematic issues
### Random issues
- `unknown: 1 failure(s) (possibly random)`

### Systematic issues explicitly noted
- All slice estimates are unreliable because sample sizes are below 30
- Only observed failure is a generation error, not a timeout-related symptom
- No previous-round failure list was provided
- Category movement cannot be meaningfully interpreted

---

## 6. Baseline Comparison

## Headline comparison
- **Baseline score:** 0.91
- **Experiment score:** 0.80
- **Delta:** **-0.11**

## Regression summary
The current experiment underperformed baseline by 11 points.

## Specific regression observed
A task that previously passed regressed:

- **Task:** `transfer_funds`
- **Baseline status:** passed (`baseline_failed=false`)
- **Current status:** failed
- **Current failure reason:** `dirgraph_violation`

So this is not just aggregate drift; there is a concrete task-level regression.

## Relevance to original objective
The baseline comparison does **not** show evidence that raising timeout reduced timeout-related failures:
- no timeout failures are reported in the sampled failure,
- no reduction in timeout counts is demonstrated,
- the only observed regression is unrelated to the hypothesized mechanism.

## Reliability caveat
This comparison is based on an extremely small sample. Therefore:
- the **measured regression is real for this sample**,
- but the **causal effect of timeout change remains unproven**.

---

## 7. Next

The next experiment should investigate the hypothesis more rigorously and isolate whether timeout changes have any real effect.

## Recommended next experiment
### A. Run a controlled A/B comparison with adequate sample size
Use:
- **Control:** original timeout
- **Treatment:** increased timeout
- **At least tens of samples per slice**, not `n=1`

Minimum recommendation:
- repeated runs of `sopbench-bank-smoke-5`
- enough repetitions to estimate:
  - pass rate,
  - timeout failure count,
  - median runtime,
  - p90 runtime

## B. Verify the timeout change was the only variable changed
Before rerunning:
- capture the exact config diff
- print resolved runtime config
- confirm model, tools, retries, and prompts are unchanged

This addresses the flagged risk of **multi-variable confusion**.

## C. Track the right failure metrics
Because the hypothesis is about timeout-related false failures, the next run must explicitly count:
- `timeout`
- `deadline_exceeded`
- startup/init failures
- handshake failures
- network failures

Without these, the experiment cannot validate the hypothesis.

## D. Investigate `transfer_funds` separately
The current failure points to a different issue:
- inspect the `transfer_funds` trajectory
- inspect graph/ordering constraints
- determine why the sequence
  - `internal_check_username_exist`
  - `transfer_funds`
  resulted in `dirgraph_violation`

This should be treated as a separate debugging track from timeout tuning.

## E. Decision rule for the next round
Keep the timeout increase only if a larger controlled experiment shows:
- meaningful reduction in timeout-related failures, and
- net score improvement over baseline.

Do **not** infer anything from the current round beyond:
- the current evidence is insufficient,
- the observed failure does not match the hypothesized failure mode,
- the sampled score regressed.

---

# Final Summary

- **Hypothesis tested:** increasing per-task timeout would reduce false timeout/startup/handshake/network failures.
- **Observed result:** score decreased from **0.91** to **0.80** (**Δ = -0.11**).
- **Observed failure:** `transfer_funds` failed with **`dirgraph_violation`**, after successful tool calls.
- **Interpretation:** the sole observed failure is a **generation/planning error**, not evidence about timeout behavior.
- **Final verdict:** **REJECT**
- **Next step:** run a larger, controlled A/B timeout experiment and separately inspect the `transfer_funds` graph-constraint failure.
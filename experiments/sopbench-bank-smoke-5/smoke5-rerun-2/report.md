# Experiment Report: `smoke5-rerun-2`

## 1. Hypothesis

**Tested hypothesis:**  
If smoke failures are primarily caused by MCP server startup taking longer than the current readiness window, then **doubling only the MCP server readiness/startup timeout** should reduce **early connection and initialization failures** while leaving downstream task execution behavior unchanged.

**Why this was tested:**  
The intervention targeted a narrow suspected bottleneck: MCP server readiness timing. The intended causal chain was:

- current readiness window too short
- MCP server occasionally not ready before timeout
- early connection / initialization failures occur
- increasing only startup timeout should reduce those failures

This was explicitly intended to **not** affect:
- per-task execution logic
- retries
- prompts
- model behavior
- tool configuration
- concurrency

So the experiment was designed as an isolation test of **startup readiness latency** only.

---

## 2. Modifications

### Intended modification scope
The approach specifies a **single-parameter change**:

- **Double MCP server readiness/startup timeout**
- Example: `10000 ms -> 20000 ms`

### Exact change class
Per the plan, the only allowed runtime change was one of:
- config key such as `mcp_server_startup_timeout_ms`
- equivalent env var such as `MCP_SERVER_STARTUP_TIMEOUT_MS`
- equivalent hardcoded fallback/default if that was the actual runtime source

### Additional allowed change
- Optional logging to print the effective MCP startup timeout at launch

### What is evidenced in the provided run data
The experiment metadata clearly identifies the intervention as:

- **“increase only the MCP server readiness/startup timeout to 2x its current value”**

However, the provided results do **not** include:
- the actual file modified
- the prior timeout value
- the new timeout value
- a config diff
- a runtime config dump showing the applied value
- startup latency logs confirming the new threshold was exercised

Therefore, the report can state the **intended exact modification**, but **cannot verify from the evidence supplied** that the runtime setting was actually loaded and used.

### Prompts / model / code changes
No prompt or model changes were described as part of the intervention.  
No tool configuration changes were described.  
No retry or task-timeout changes were described.

**Evidence-supported summary of modifications:**  
- Intended change: **MCP startup/readiness timeout doubled**
- Other behavior: **intended unchanged**
- Runtime verification of the change: **not evidenced in provided data**

---

## 3. Results

## Overall score
- **Baseline:** `0.91`
- **Current:** `0.80`
- **Delta:** `-0.11`

This is a **regression**, not an improvement.

## Gate result
- **Verdict:** `REJECT`
- **Reason:** Score did not improve: `0.9100 → 0.8000` (`Δ = -0.1100`)
- Threshold referenced by gate: `0.02`

## Metric improvement
- `metric_improved: false`

## Signal strength
- **Signal strength:** `weak`

## Sample size / reliability
The result is based on an extremely small sample:
- slice sample size shown: `1`
- reliability: `false` / `UNRELIABLE`

The analysis explicitly states:
- **“With total_tasks=1, the observed drop is a single-task outcome and cannot establish a stable performance change.”**

## Per-category breakdown

### Failure classification
- **generation_error:** `1`

### Slice changes
Only one slice is reported:

- **other**
  - delta: `0.0`
  - sample size: `1`
  - reliable: `false`
  - current rate: `0.0`
  - previous rate: `null`

This category-level output is not sufficiently informative for strong inference because:
- n = 1
- previous category rate is unavailable
- top-level categorization is inconsistent with raw data

### Failure taxonomy observed in this run
Observed failure inventory contains **1 failure**:

- **Task:** `transfer_funds`
- **Task ID:** `transfer_funds_v0`
- **Passed:** `false`
- **Completed:** `true`
- **Failure reason:** `dirgraph_violation`
- **Pipeline stage:** `generation_error`
- **Raw category:** `other`
- **Top-level sampled_failures bucket:** `unknown`
- **Tool calls made:**  
  - `internal_check_username_exist`
  - `transfer_funds`

## Hypothesis-targeted result
The critical experiment question was whether startup/readiness failures would decrease.

Observed:
- **Failures matching target hypothesis:** `0`
- **Failures not matching target hypothesis:** `1`

So this run produced **no direct evidence** that the timeout change improved the intended failure mode.

---

## 4. Verdict

# REJECT

### Justification
This experiment should be rejected for the current round for two independent reasons:

1. **Primary metric regressed**
   - Score fell from `0.91` to `0.80`
   - Absolute delta: `-0.11`

2. **Observed failure does not test the hypothesis**
   - The only failure was a **generation/planning failure** (`dirgraph_violation`)
   - It occurred **after successful tool access**
   - That is inconsistent with the intervention target of **early MCP startup/readiness failures**

### Why not ACCEPT
Acceptance would require evidence that:
- startup-related failures decreased, or
- total score improved meaningfully under comparable conditions

Neither occurred.

### Why not conclude strongly from the regression
Although the run regressed, the sample is too small (`n=1`) to claim the timeout change itself caused worse performance. The correct interpretation is:

- **reject this experiment outcome**
- **do not over-attribute causality**
- **collect more diagnostic evidence before concluding about the timeout hypothesis**

---

## 5. Failure Analysis

## Failure summary
There was **one observed failure**, classified as:

- **Pipeline stage:** `generation_error`
- **Failure reason:** `dirgraph_violation`
- **Task:** `transfer_funds`

## Categorized failure breakdown

### A. Startup/readiness failures
**Count:** `0`

No failures were reported in categories expected under the hypothesis, such as:
- connection refused during startup
- readiness probe timeout
- handshake timeout
- tool list fetch failure immediately after launch
- initialization failure

This is the most important negative result in the experiment.

### B. Generation/planning failures
**Count:** `1`

#### Example
- **Task:** `transfer_funds`
- **Failure reason:** `dirgraph_violation`
- **Tools used successfully:**  
  - `internal_check_username_exist`
  - `transfer_funds`

#### Interpretation
The system:
- successfully reached tool-usage stage
- invoked at least two tools
- failed because of an action-order / policy / graph constraint violation

This strongly suggests the failure was in:
- planning
- constraint handling
- allowed transition logic
- tool sequencing

It does **not** suggest:
- MCP server startup failure
- readiness timeout
- connection initialization failure

## Evidence that the failure is outside the hypothesis target
The analysis states:

- **“The sole failure was a generation_error (dirgraph_violation in transfer_funds) after successful tool access, which is inconsistent with the stated startup-timeout hypothesis.”**

That is the key failure-analysis conclusion.

## Reporting/data quality issues identified
The analysis also flags several meta-issues:

- **shallow_reporting**
- **premature_abandonment**
- **regression_ignorance**
- raw analysis also mentions **multi_variable_confusion**

And systematic issues include:
- all slice estimates unreliable because `n=1`
- no prior-round failure inventory
- sampled failure did not exercise startup/readiness bottleneck
- category inconsistency: top-level `unknown` vs raw category `other`

These issues limit inference quality.

---

## 6. Baseline Comparison

## Score comparison
- **Baseline score:** `0.91`
- **Experiment score:** `0.80`
- **Change:** `-0.11`

This is an **11-point absolute decline**.

## Regression status
The experiment analysis identifies the following regression-relevant facts:

1. **Primary score decreased from 0.91 to 0.8**
2. The observed failure was:
   - `transfer_funds`
   - `dirgraph_violation`
   - a `generation_error`
   - **not** a startup/readiness failure targeted by the intervention

## Baseline-alignment issue
The failing task includes:
- `baseline_failed: false`

This means:
- the task failed in the current experiment
- it had **not** failed in baseline, based on the supplied record

So this run introduced a failure on a task that baseline did not fail on.

## What cannot be claimed from baseline comparison
Because sample size is only `1`, the following cannot be established reliably:
- stable overall regression magnitude
- failure distribution shift
- category-level rate changes
- whether startup failures truly improved or remained unchanged

## Strongest justified baseline statement
Compared to baseline:
- the run score was lower by `0.11`
- the only observed failure was new relative to baseline for that task
- the failure mode was unrelated to the timeout hypothesis

---

## 7. Next

## Recommended next experiment
The next experiment should **not** simply repeat the current conclusion. It should test the hypothesis with instrumentation and adequate sample size.

### Immediate next step
Run the same timeout intervention again, but with:

- **materially larger sample size**
  - minimum: `5` runs to match the intended smoke batch
  - preferable: `10–20` runs

### Required instrumentation
Add or verify explicit logging for:
- `mcp_server_startup_timeout_ms`
- server process launch time
- readiness success/failure time
- startup duration
- first tool call latency
- connection/init error counts

At minimum, capture:
- `mcp_server_start_time`
- `mcp_server_ready_time`
- `mcp_startup_duration_ms`
- `startup_result`
- `failure_stage`

### Why this is necessary
The current run does not show whether:
- the new timeout was actually applied
- the MCP server ever approached the old timeout threshold
- any failure was prevented by the longer readiness window

Without those measurements, the experiment does not directly test the stated mechanism.

## Parallel investigation
Independently inspect the `transfer_funds` trace for:
- invalid tool ordering
- graph/policy constraints
- action sequencing errors
- prompt or planner behavior causing `dirgraph_violation`

This should be treated as a separate issue because the observed regression appears **task-planning related**, not startup related.

## Best next experiment statement
**Next experiment:** rerun the timeout-only change on the same benchmark slice with startup/readiness instrumentation and enough trials to estimate startup-failure rates. In parallel, open a separate investigation for `transfer_funds` `dirgraph_violation`, since that failure mode is orthogonal to the MCP readiness-timeout hypothesis.

---

## Concise Conclusion

This experiment tested whether doubling MCP startup/readiness timeout would reduce early initialization failures. It did **not** produce evidence supporting that hypothesis. The only observed failure was a **generation_error** (`dirgraph_violation`) in `transfer_funds` after successful tool access, which is outside the intervention target. The score regressed from **0.91 to 0.80** (`Δ = -0.11`), and the run is formally **REJECTED**. Because the sample size was only **1**, the correct next move is a larger, instrumented rerun rather than a firm conclusion about timeout efficacy.
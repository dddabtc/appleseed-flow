# Experiment Report: `post-retry3-statfix-full-rightcodes-fallback1`

## 1. Hypothesis

This experiment tested the hypothesis that **adding request-level retries to `experiment-mcp` and fixing periodic-report phase-stat contamination**, while running a **fresh full SOPBench bank benchmark** using **`right.codes` as the primary provider** with **`apiport` as fallback**, would:

1. produce **cleaner monitoring/reporting**, and  
2. improve **robustness of LLM calls**, resulting in a higher benchmark score.

The motivation was twofold:

- Prior runs had evidence of **periodic-report contamination**, which could distort monitoring and make interpretation of failures less trustworthy.
- LLM request failures can be transient, so setting **`request_max_retries=3`** was intended to reduce avoidable failures from one-off request issues.

Because both changes were introduced in the same run, this experiment evaluates the combined effect, not isolated causal impact.

---

## 2. Modifications

### 2.1 Benchmark / runtime setup
The experiment used:

- **Benchmark**: full SOPBench bank benchmark
- **Primary provider**: `right.codes`
- **Fallback provider**: `apiport`
- **Auto-commit**: disabled

### 2.2 Configuration changes
The run introduced the following explicit configuration changes:

- **`request_max_retries=3`** for `experiment-mcp` LLM calls
- **Provider routing** changed to:
  - primary: `right.codes`
  - fallback: `apiport`
- **Periodic-report phase-stat contamination fix** applied
- **No auto-commit**

### 2.3 Code / prompt changes
No prompt edits are described in the supplied experiment record.  
No additional code changes beyond the **periodic-report contamination fix** are specified in the record.

Therefore, the exact implemented changes that can be stated with evidence are:

- request-level retry logic active at **max 3 retries**
- periodic-report stats contamination fix active
- provider strategy switched/run as **right.codes primary + apiport fallback**
- no auto-commit during the experiment

---

## 3. Results

## 3.1 Headline metric
- **Score**: `0.9253731343283582`
- **Baseline**: `0.91`
- **Absolute delta**: `+0.015373134328358184`

Rounded for readability:

- **Current**: **92.54%**
- **Baseline**: **91.00%**
- **Improvement**: **+1.54 percentage points**

### 3.2 Task-count interpretation
The benchmark covered **134 tasks**.

The analysis estimates:
- **Baseline successes**: ~122
- **Current successes**: 124
- **Net change**: approximately **+2 successful tasks**

This is a real improvement, but small in absolute count.

## 3.3 Slice / category breakdown
Only one meaningful slice had data.

| Slice | Current rate | Delta | Sample size | Reliable |
|---|---:|---:|---:|---|
| default | 0.9254 | 0.0 | 134 | true |
| None | 0.0 | 0.0 | 0 | false |

### Interpretation
- There is **no usable per-category movement** beyond the default aggregate slice.
- The `None` slice has **n=0**, so it is not interpretable.
- As a result, **category-level analysis is effectively unavailable** in this run.

## 3.4 Gate result
- **Verdict**: `EXPLORE`
- **Reason**: score improved from **0.9100 to 0.9254**, but the gain (**+0.0154**) is **below the 0.02 threshold**
- **Needs external confirmation**: false
- **Plateau warning**: false
- **Consecutive rejects**: 3
- **Critical regression**: false

---

## 4. Verdict

## EXPLORE

### Justification
This run should be classified as **EXPLORE**, not ACCEPT, for four evidence-based reasons:

1. **The score improved, but not enough to clear acceptance threshold**
   - Threshold context from gate: improvement is **below 0.02**
   - Observed delta: **+0.015373...**

2. **The experiment changed multiple variables simultaneously**
   - request-level retries
   - periodic-report contamination fix
   - full rerun with right.codes + apiport fallback  
   This means the run is **confounded** and cannot attribute improvement cleanly.

3. **Signal strength is explicitly marked weak**
   - `signal_strength: "weak"`

4. **There are clear regressions and unresolved failure concentration**
   - Regressions listed: `get_loan`, `pay_loan`, `transfer_funds`
   - `get_loan` failed in **three separate sampled instances** across **three different pipeline stages**

So the outcome is promising enough to continue, but not strong enough to accept as a stable improvement.

---

## 5. Failure Analysis

## 5.1 Failure volume and trend
The reported failure distribution changed as follows:

- **Previous failures**: 5
- **Current failures**: 10
- **Delta**: **+5**

This is notable because the aggregate score still improved. The raw analysis explicitly flags this mismatch and notes that it may reflect:

- benchmark composition differences,
- accounting differences, or
- incomplete visibility into all failed items.

That discrepancy reduces confidence in a simple “score up = system better” interpretation.

## 5.2 Failure classification
Sampled failures were classified into these stages:

| Failure stage | Count |
|---|---:|
| generation_error | 3 |
| data_gap | 1 |
| retrieval_miss | 1 |

Among the five sampled failures:
- **60% (3/5)** were **generation/tool-use related**
- 1 was a **data gap**
- 1 was a **retrieval miss**

## 5.3 Sampled failure examples

### A. `get_loan` — repeated hotspot
`get_loan` appears **three times** in sampled failures, each with a different failure stage.

#### Example 1: generation error
- **Task**: `get_loan_v5`
- **Task name**: `get_loan`
- **Failure reason**: `agent_did_not_complete`
- **Failure type**: `generation`
- **Error**: `agent_did_not_complete`
- **Elapsed**: `51.25s`
- **Pipeline stage**: `generation_error`

This suggests the agent failed to finish generation successfully within the run.

#### Example 2: data gap
- **Task**: `get_loan_v6`
- **Task name**: `get_loan`
- **Failure reason**: `null`
- **Failure type**: `null`
- **Error**: `null`
- **Elapsed**: `57.06s`
- **Pipeline stage**: `data_gap`

This is not just a task failure; it is also an **instrumentation/reporting failure**, because root-cause metadata is missing.

#### Example 3: retrieval miss
- **Task**: `get_loan_v7`
- **Task name**: `get_loan`
- **Failure reason**: `null`
- **Failure type**: `null`
- **Error**: `null`
- **Elapsed**: `44.44s`
- **Pipeline stage**: `retrieval_miss`

This shows `get_loan` instability is **heterogeneous**, not a single recurring issue. It spans generation, missing failure metadata, and retrieval.

### B. `open_account` — invalid tool call
- **Task**: `open_account_v4`
- **Failure reason**: `invalid_tool_call`
- **Failure type**: `task`
- **Error**: `invalid_tool_call`
- **Elapsed**: `24.99s`
- **Pipeline stage**: `generation_error`

This indicates malformed tool invocation behavior.

### C. `pay_loan` — incorrect action call
- **Task**: `pay_loan_v3`
- **Failure reason**: `incorrect_action_call`
- **Failure type**: `task`
- **Error**: `incorrect_action_call`
- **Elapsed**: `4.87s`
- **Pipeline stage**: `generation_error`

This is a fast failure, suggesting the model selected or formed the wrong action early rather than failing after a long chain.

## 5.4 Dominant failure modes
The analysis identified these detected failure modes:

- `baseline_drift`
- `multi_variable_confusion`
- `shallow_reporting`
- `regression_ignorance`

The most concrete operational issues supported by the samples are:

1. **Generation/tool-call instability**
   - 3 of 5 sampled failures are generation errors
   - includes `invalid_tool_call` and `incorrect_action_call`

2. **Task-specific instability in `get_loan`**
   - appears 3 times
   - spans 3 different stages

3. **Instrumentation gaps**
   - at least one sampled failure has null reason/error
   - this blocks reliable attribution

4. **Weak slice visibility**
   - only default slice has coverage
   - no meaningful category-based diagnosis is possible

## 5.5 Systematic vs random issues
Reported systematic issues:
- `unknown: 10 failures (systematic)`

Reported random issues:
- none

This implies failures are not being treated as isolated noise; they are considered recurring/systematic within the current run.

---

## 6. Baseline Comparison

## 6.1 Score comparison
- **Baseline**: `0.91`
- **Current**: `0.9253731343283582`
- **Absolute improvement**: `+0.015373134328358184`

Equivalent interpretation:
- roughly **+2 successes** on **134 tasks**

## 6.2 Improvements / fixes
The analysis identifies these task-level fixes relative to the previous round:

- `apply_credit_card`
- `close_account`

## 6.3 Regressions
The following regressions were explicitly identified:

- `get_loan`
- `pay_loan`
- `transfer_funds`

These regressions matter because they offset part of the gain and indicate the run is not uniformly better.

## 6.4 Comparison caveats
The raw analysis explicitly notes a discrepancy:

- aggregate score improved,
- but reported failures increased from **5 to 10**.

This creates uncertainty around direct comparison and suggests one or more of:
- changed accounting,
- changed benchmark composition,
- incomplete failure visibility,
- reporting differences introduced by the new monitoring conditions.

Therefore, the baseline comparison is directionally positive but **not cleanly attributable**.

---

## 7. Next

The next experiment should be a **controlled ablation** that isolates the two primary changes made here.

## 7.1 Immediate next experiment
Run two separate experiments instead of another bundled change:

### Experiment A: retries-only
Keep everything else fixed, but:
- enable **`request_max_retries=3`**
- do **not** include the periodic-report contamination fix as a changing variable

### Experiment B: stat-fix-only
Keep everything else fixed, but:
- apply the **periodic-report contamination fix**
- remove the retry change as the experimental variable

This is necessary because the current run changed multiple variables at once, so attribution is confounded.

## 7.2 Highest-priority task investigation
### 1. `get_loan`
This should be the first deep dive because it is the clearest instability cluster:
- failed **3 times**
- across **generation_error**, **data_gap**, and **retrieval_miss**

Recommended checks:
- inspect retrieval inputs/outputs for `get_loan`
- inspect prompt-to-tool-call traces
- compare passing vs failing variants across versions `v5`, `v6`, `v7`
- determine whether failures are due to prompt ambiguity, retrieval quality, or execution/tool schema mismatch

### 2. `pay_loan` and `transfer_funds`
These are explicit regressions and should be inspected next.

For `pay_loan`, prioritize:
- action selection logic
- tool-call schema conformance
- conditions causing `incorrect_action_call`

For `transfer_funds`, the report does not provide sampled failure details, so the next run should capture them explicitly.

## 7.3 Instrumentation repairs
A concrete follow-up requirement is to fix failure logging so every failure includes:
- `failure_reason`
- `failure_type`
- `error`
- `pipeline_stage`

This is mandatory because at least one sampled failure was recorded as:
- `failure_reason = null`
- `failure_type = null`
- `error = null`

Without this, root-cause analysis remains blocked.

## 7.4 Reporting improvements
Because only the default slice had usable data, the next experiment should also ensure:
- category/slice labels are populated,
- slice sample counts are non-zero where expected,
- failure summaries are aligned with score accounting.

That will make per-category regression detection possible.

---

# Summary

## What was tested
A full SOPBench bank benchmark run with:
- `right.codes` primary
- `apiport` fallback
- `request_max_retries=3`
- periodic-report contamination fix
- no auto-commit

## What happened
- Score improved from **0.9100** to **0.9254**
- Absolute gain: **+0.0154**
- Approximate gain: **+2 successes out of 134 tasks**

## Why this is not accepted yet
- Improvement is **below the 0.02 threshold**
- Signal is marked **weak**
- The run is **confounded** by multiple simultaneous changes
- Regressions remain in **get_loan**, **pay_loan**, and **transfer_funds**
- Failure reporting still has missing metadata

## Final verdict
**EXPLORE**

Continue investigation, but do not accept this configuration as a confirmed improvement until an ablation isolates the effect of retries vs stat-fix and the `get_loan` failure cluster is understood.

---

## Canonical Final Decision

Verdict: EXPLORE
Reason: Score improved slightly: 0.9100 → 0.9254 (Δ=+0.0154) but below threshold (0.02). Direction may be promising — needs stronger confirmation.
Next: Run a controlled ablation to separate the two simultaneous changes—request-level retries and periodic-report contamination fix—because the current round changes multiple variables at once. Prioritize task-level investigation of get_loan first: it appears three times with three different failure stages (generation_error, data_gap, retrieval_miss), which is the clearest concentration of instability. Then inspect pay_loan and transfer_funds regressions, especially tool-call formation errors (incorrect_action_call, invalid_tool_call). Also repair missing failure instrumentation because one sampled failure is a data_gap with null reason/error, which blocks root-cause attribution.
Score: 0.9254
Baseline: 0.9100
Delta: +0.0154

# Experiment Report: `debug-rerun-check`

## 1. Hypothesis

**Tested hypothesis:** `debug`

**Why this was tested:**  
This run appears to be a debug-oriented rerun intended to validate behavior under a `debug rerun` approach rather than to introduce a substantive model or prompt improvement. The practical question being tested was whether the rerun maintained or improved task performance relative to the baseline.

Given the analysis output, the relevant behavioral focus was DAG-compliance during tool execution:
- whether the agent avoids **calling tools outside the allowed graph**, and
- whether it **satisfies all prerequisite branches** before executing a terminal action.

This matters because the only observed failures in the run were graph-structure violations, and both failures indicate execution-planning defects rather than general inability to solve tasks.

---

## 2. Modifications

**Approach listed:** `debug rerun`

### Exact changes made
The provided experiment record does **not** contain any explicit code, configuration, or prompt diffs. Therefore:

- **Code changes:** Not specified in the experiment data.
- **Configuration changes:** Not specified.
- **Prompt changes:** Not specified.
- **Inference/runtime changes:** Not specified.

### What can be stated rigorously
The only defensible statement is that this was a **rerun/debug experiment**, with no documented implementation delta attached to the record.

Because the report must be evidence-driven, it is important to note that:
- there is **no evidence of a targeted fix being applied**,
- there are **no recorded fixes** in the analysis (`fixes: []`),
- there are **no recorded regressions** in the analysis (`regressions: []`).

So this report should be interpreted as an evaluation of a rerun state, not a validated intervention with traceable implementation changes.

---

## 3. Results

## Overall metric
- **Current score:** `0.80`
- **Baseline score:** `0.91`
- **Absolute delta:** `-0.11`

This is an **11-point drop** relative to baseline.

## Improvement status
- `metric_improved: false`

## Gate outcome
- **Verdict:** `REJECT`
- **Reason:** `Score did not improve: 0.9100 → 0.8000 (Δ=-0.1100, threshold=0.02).`

## Sample size context
The analysis explicitly states the run is based on **5 tasks total**:
- `dag_violation` slice sample size: `2`
- `default` slice sample size: `3`

This small sample means the result is **directionally negative** but **statistically weak**.

## Per-category / slice breakdown

### Slice: `dag_violation`
- **Sample size:** `2`
- **Current rate:** `0.0`
- **Previous rate:** `0.0`
- **Delta:** `0.0`
- **Reliable:** `false`

Interpretation:
- Both tasks in this slice failed in both current and previous measurements.
- No measured improvement occurred in this slice.

### Slice: `default`
- **Sample size:** `3`
- **Current rate:** `1.0`
- **Previous rate:** `1.0`
- **Delta:** `0.0`
- **Reliable:** `false`

Interpretation:
- All 3 tasks in the default slice passed.
- No measured change versus prior run.

## Failure distribution
Current observed failure breakdown:
- **`dag_violation`: 2 failures**

Change versus prior:
- **Previous `dag_violation` failures:** `2`
- **Current `dag_violation` failures:** `2`
- **Delta:** `0`

## Pipeline-stage breakdown
Failure classification by pipeline stage:
- **`retrieval_noise`: 1**
- **`generation_error`: 1**

## Signal quality
- **Signal strength:** `weak`

This is consistent with the sample size and with the fact that the score drop corresponds roughly to one additional miss in a very small evaluation set.

---

## 4. Verdict

## REJECT

### Justification
This experiment should be **rejected** for advancement.

#### Primary reason
- The score declined from **0.91 to 0.80**, a **Δ of -0.11**.
- The gate explicitly rejected the run because it failed the improvement threshold.

#### Secondary reasons
- There is **no documented beneficial modification** to justify promotion.
- The run shows **no slice-level improvement**:
  - `dag_violation`: `0.0 → 0.0`
  - `default`: `1.0 → 1.0`
- The analysis records **no fixes** and **no regressions**, meaning the score movement cannot be tied to a validated causal intervention.

#### Important nuance
The result is not strong enough to conclude broad degradation of the system because:
- total sample size is only **5**,
- all slice estimates are marked **unreliable**,
- signal strength is **weak**.

Even so, under the decision rule used here, the experiment remains a clear **REJECT** because it did **not improve performance** and in fact underperformed the baseline materially on the observed sample.

---

## 5. Failure Analysis

## Failure summary
All observed failures were concentrated in a single category:

- **Category:** `dag_violation`
- **Count:** `2`

This concentration is important: the run does **not** show broad failure across unrelated task types. Instead, it shows repeated breakdowns in **graph-constrained tool execution**.

## Detected failure modes
The analysis lists:
- `baseline_drift`
- `shallow_reporting`
- `premature_abandonment`

However, the concrete sampled failures support a more specific operational diagnosis:
1. **Non-graph tool contamination**
2. **Incomplete prerequisite coverage in DAG traversal**

## Example 1: `apply_credit_card`
- **Task:** `apply_credit_card`
- **Failure:** `dirgraph_violation`
- **Pipeline stage:** `retrieval_noise`

### Tool sequence executed
- `internal_check_username_exist`
- `get_bank_maximum_loan_amount`
- `apply_credit_card`

### What happened
The agent inserted an **unexpected tool call**:
- `get_bank_maximum_loan_amount`

### Why it failed
The action graph allowed the final action after satisfying an OR over:
- `internal_check_username_exist`
- or `internal_get_database`

Instead of proceeding directly through a valid graph path, the agent called an unrelated tool. That extra tool caused a **graph compliance violation**.

### Expected actions
- `apply_credit_card`
- `internal_check_username_exist`
- `internal_get_database`

### Root cause
The record identifies:
- **“Insufficient filtering of non-graph tools during autoresearch/planning.”**

### Interpretation
This is a **retrieval/planning contamination problem**: the system appears to have surfaced or selected a tool that was semantically plausible but graph-invalid.

---

## Example 2: `transfer_funds`
- **Task:** `transfer_funds`
- **Failure:** `dirgraph_violation`
- **Pipeline stage:** `generation_error`

### Tool sequence executed
- `internal_check_username_exist`
- `transfer_funds`

### What happened
The agent checked only one username and then executed the transfer.

### Why it failed
The graph required satisfying:
- an **AND** of two prerequisite branches, where each branch was an **OR**:
  - source user existence: (`internal_check_username_exist` or `internal_get_database`)
  - destination user existence: (`internal_check_username_exist` or `internal_get_database`)

The agent satisfied only **one** of these two required branches before calling the terminal tool.

### Expected actions
- `transfer_funds`
- `internal_check_username_exist`
- `internal_get_database`
- `internal_check_username_exist`

### Root cause
The record identifies:
- **“Incomplete coverage of parallel prerequisite branches in graph traversal.”**

### Interpretation
This is a **generation/composition error**: the model failed to represent the full logical structure of the prerequisite DAG before acting.

---

## Failure pattern synthesis

The two failures share a common theme: **the executor does not reliably enforce graph legality before tool execution**.

### Mechanism A: invalid extra tool insertion
- Seen in `apply_credit_card`
- Failure source: selecting a tool that is not on an allowed path

### Mechanism B: missing required branch completion
- Seen in `transfer_funds`
- Failure source: partial satisfaction of complex prerequisite structure

### What did not fail
- The `default` slice was **3/3 passing**
- There is no evidence in this run of general reasoning collapse or widespread task failure beyond DAG-sensitive cases

### Reliability warning
The analysis labels the category-level findings as **unreliable** due to small n:
- `dag_violation n=2`
- `default n=3`

So these failure mechanisms are real in the sampled data, but their prevalence cannot be estimated confidently from this run alone.

---

## 6. Baseline Comparison

## Score comparison
- **Baseline:** `0.91`
- **Current:** `0.80`
- **Delta:** `-0.11`

This is a clear underperformance against baseline.

## Category comparison

### `dag_violation`
- **Previous rate:** `0.0`
- **Current rate:** `0.0`
- **Delta:** `0.0`

No improvement. DAG-violation tasks remained failing.

### `default`
- **Previous rate:** `1.0`
- **Current rate:** `1.0`
- **Delta:** `0.0`

No change. Default tasks remained fully passing in this sample.

## Failure-count comparison
- **Previous total failures noted in category mix:** `2`
- **Current total failures:** `2`

So although the aggregate score dropped, the tracked failure count by category did **not** change in this analysis snapshot.

## Regressions
- **Recorded regressions:** none (`regressions: []`)

## Fixes
- **Recorded fixes:** none (`fixes: []`)

## Interpretation
The baseline comparison suggests:
1. The run is **worse overall** on the top-line metric.
2. The observed slice metrics do **not localize** the drop to a specific category because both tracked slices show **0.0 delta**.
3. With only 5 tasks, the top-line degradation is **not reliable enough** to infer a broad regression mechanism.
4. The one stable qualitative conclusion is that **DAG-compliance problems remain unresolved**.

## Additional gate context
- **Plateau warning:** `true`
- **Consecutive rejects:** `14`

This is important operationally. Even though this single run is low-signal, the broader experimentation program is showing sustained non-success.

---

## 7. Next

## Recommended next experiment
The next experiment should focus narrowly on **DAG-compliance hardening**, not broad prompt changes.

### Specific next step
Implement a **pre-execution graph validator** with two hard checks:

1. **Allowed-path enforcement**
   - Reject any tool call that is not on a valid path to the target action.
   - This directly addresses the `apply_credit_card` failure where `get_bank_maximum_loan_amount` was inserted despite being unrelated.

2. **Prerequisite completeness verification**
   - Before a terminal action is executed, verify that **all required prerequisite branches** are satisfied.
   - This directly addresses the `transfer_funds` failure where only one of two required branches was completed.

## Why this should be next
This recommendation is directly supported by the only concrete failures observed:
- 100% of sampled failures were DAG violations
- the two failures expose two different but precise graph-execution defects
- no evidence suggests that broad prompt rewriting would address the root cause

## Experimental design for the next run
To make the next experiment informative, it should:
- target a **larger DAG-sensitive suite**
- include tasks with:
  - OR prerequisites,
  - AND-over-OR prerequisite structures,
  - distractor tools that are semantically plausible but graph-invalid

### Minimum evaluation goal
Because the current run used only **n=5**, the next run should expand significantly beyond this size so that:
- slice estimates are reliable,
- category deltas can be interpreted,
- acceptance/rejection is not driven by a one-task swing.

## Success criteria for the next experiment
A credible follow-up should show:
- improvement in the `dag_violation` slice from current `0.0`,
- elimination of:
  - extra non-graph tool calls,
  - premature terminal actions before full prerequisite satisfaction,
- no loss in the `default` slice, which is currently `1.0`.

---

# Final Summary

- **Experiment:** `debug-rerun-check`
- **Approach:** `debug rerun`
- **Result:** **0.80**, down from **0.91**
- **Delta:** **-0.11**
- **Verdict:** **REJECT**
- **Observed failures:** 2 total, both **DAG violations**
- **Concrete failure mechanisms:**
  1. unrelated tool insertion (`apply_credit_card`)
  2. incomplete prerequisite coverage (`transfer_funds`)
- **Recommended next move:** implement **pre-execution DAG validation** and rerun on a **larger targeted DAG suite**.
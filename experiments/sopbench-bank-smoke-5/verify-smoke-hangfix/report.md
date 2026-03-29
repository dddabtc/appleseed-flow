# Experiment Report: `verify-smoke-hangfix`

## 1. Hypothesis

**Tested hypothesis:** *the outer lifecycle now returns correctly after inner completion.*

This experiment was designed to verify whether a **subprocess-completion escape hatch** fixed a suspected lifecycle hang, specifically whether the **outer lifecycle exits after the inner task completes**.

### Why this was tested
A prior concern was that execution could hang or fail to return control properly after inner completion. To test that, the experiment reran a **5-task smoke sample** after introducing the escape hatch. The intent was not to improve task quality directly, but to confirm the lifecycle behavior under a lightweight end-to-end run.

### Experimental approach
- **Experiment name:** `verify-smoke-hangfix`
- **Approach:** rerun 5-task smoke after subprocess-completion escape hatch
- **Sample size:** 5 tasks

### Key caveat
The resulting evidence is **not sufficient to validate or invalidate the lifecycle hypothesis**. The observed metric change is confounded by unrelated DAG-compliance failures, and the sample is too small to support a causal conclusion about lifecycle behavior.

---

## 2. Modifications

### Change introduced
The experiment reran the smoke benchmark **after adding a subprocess-completion escape hatch** intended to ensure the outer lifecycle returns after inner completion.

### Exact changes recoverable from provided data
The dataset only explicitly identifies the modification at the level of behavior:

- **Lifecycle/control-flow modification:** added a **subprocess-completion escape hatch**
- **Purpose of modification:** ensure outer lifecycle returns after inner task completion
- **Evaluation configuration:** reran a **5-task smoke test**

### What is not specified in the provided record
The input does **not** include exact code diffs, config values, or prompt text changes. Therefore, no further implementation details can be stated without inventing information.

### Important implication
Because no other intentional benchmark-targeted changes are described, the expectation was that if the hang fix worked and did not alter task behavior, benchmark outcomes should remain roughly stable. Instead, the score moved from **0.91 to 0.80**, but the failure profile indicates that movement is **not attributable to demonstrated lifecycle behavior**.

---

## 3. Results

## Overall score
- **Current score:** 0.80
- **Baseline score:** 0.91
- **Delta:** **-0.11**

This is a regression of **0.11 absolute**, which on a 5-task sample corresponds roughly to **one additional failed task-equivalent**.

## Gate result
- **Verdict from gate:** `REJECT`
- **Reason:** score did not improve: **0.9100 → 0.8000** with **Δ = -0.1100**
- **Improvement threshold:** 0.02
- **Critical regression:** false
- **Plateau warning:** true
- **Consecutive rejects:** 17

## Metric improvement flag
- **metric_improved:** false

## Signal quality
- **Signal strength:** weak

## Per-slice breakdown

### Slice: `dag_violation`
- **Current rate:** 0.0
- **Previous rate:** 0.0
- **Delta:** 0.0
- **Sample size:** 2
- **Reliable:** false

### Slice: `default`
- **Current rate:** 1.0
- **Previous rate:** 1.0
- **Delta:** 0.0
- **Sample size:** 3
- **Reliable:** false

### Interpretation
There was **no measured movement in either reported slice**:
- `dag_violation`: **Δ 0.0**
- `default`: **Δ 0.0**

Both slices have **tiny sample sizes**:
- `dag_violation`: **n=2**
- `default`: **n=3**

Both are explicitly marked **unreliable**.

## Failure distribution
- **Previous DAG-violation failures:** 2
- **Current DAG-violation failures:** 2
- **Delta:** 0

### Classification of observed failures
- **retrieval_noise:** 1
- **retrieval_miss:** 1

## Regressions and fixes
- **Regressions:** none identified
- **Fixes:** none identified

This is important: despite the top-line score drop, the analysis found **no new regressions** and **no fixes** in failure composition.

---

## 4. Verdict

## REJECT

### Justification
This experiment should be rejected for rollout or for concluding success on the tested hypothesis.

#### Primary reason
The benchmark score **regressed from 0.91 to 0.80**:
- **Absolute delta:** **-0.11**
- This failed the gate requirement and triggered a **REJECT**

#### Secondary reason
The run does **not provide evidence about the lifecycle hypothesis**:
- no slice moved
- failure count remained unchanged
- observed failures are concentrated in pre-existing DAG-compliance issues
- sample size is only **5 tasks**
- all slices are marked **unreliable**

### Practical conclusion
The result is a **rejected experiment**, but not because it disproves the lifecycle fix. It is rejected because:
1. the measured score declined, and
2. the run does **not isolate or test the lifecycle mechanism cleanly enough** to support inference.

A more precise characterization is:

> **Reject as evidence for improvement; do not infer anything about the lifecycle hypothesis from this round.**

---

## 5. Failure Analysis

## Summary
All sampled failures remained concentrated in **`dag_violation`** tasks. There were **2 sampled failures**, both completed tasks that failed due to graph-compliance errors rather than hangs or lifecycle non-return.

### Failure categories
- **dag_violation:** 2 failures
- **retrieval_noise:** 1
- **retrieval_miss:** 1

### Detected failure modes
- `baseline_drift`
- `shallow_reporting`
- `regression_ignorance`
- `premature_abandonment`

The raw analysis also highlights:
- `shallow_reporting`
- `multi_variable_confusion`

## Failure 1: `apply_credit_card`
- **Task:** `apply_credit_card`
- **Failure reason:** `dirgraph_violation`
- **Pipeline stage:** `retrieval_noise`
- **Task completed:** true
- **Passed:** false

### Actual tool sequence
- `internal_check_username_exist`
- `get_bank_maximum_loan_amount`
- `apply_credit_card`

### What happened
The agent correctly began with a valid prerequisite check, then inserted an **unrelated non-graph tool**:
- `get_bank_maximum_loan_amount`

After that, it called:
- `apply_credit_card`

### Why it failed
The graph allowed the action after satisfying an OR prerequisite involving:
- `internal_check_username_exist`
- or `internal_get_database`

However, the inserted call to `get_bank_maximum_loan_amount` was **not graph-compliant** and caused a **directed-graph violation**.

### Expected action set
- `apply_credit_card`
- `internal_check_username_exist`
- `internal_get_database`

### Root cause
**Insufficient filtering of non-graph tools during autoresearch/planning.**

### Interpretation
This is not evidence of a lifecycle hang or return bug. It is evidence that the planner/executor still permits **tool contamination** from outside the allowed graph.

---

## Failure 2: `transfer_funds`
- **Task:** `transfer_funds`
- **Failure reason:** `dirgraph_violation`
- **Pipeline stage:** `retrieval_miss`
- **Task completed:** true
- **Passed:** false

### Actual tool sequence
- `internal_check_username_exist`
- `transfer_funds`

### What happened
The agent checked only one username and then executed:
- `transfer_funds`

### Why it failed
The graph required an **AND of two OR branches**:
1. source-user existence satisfied by either:
   - `internal_check_username_exist`
   - or `internal_get_database`
2. destination-user existence satisfied by either:
   - `internal_check_username_exist`
   - or `internal_get_database`

Only **one branch** was satisfied before terminal action.

### Expected action set
- `transfer_funds`
- `internal_check_username_exist`
- `internal_get_database`
- `internal_check_username_exist`

### Root cause
**Incomplete coverage of parallel prerequisite branches in graph traversal.**

### Interpretation
Again, this is not a hang-return problem. The task completed, but execution violated graph dependency requirements.

---

## Failure pattern summary

### Persistent concentration
Both observed failures are the same broad class:
- **graph compliance / DAG traversal failures**

### No evidence of lifecycle-specific failure in sampled failures
The failures show:
- task completion occurred
- failures were due to wrong tool choice or incomplete prerequisite satisfaction
- no sampled failure indicates the outer lifecycle failed to return after inner completion

### System-level implications
The raw analysis identifies several persistent issues:
1. **Persistent DAG-violation concentration**
2. **Non-graph tool contamination**
3. **Incomplete traversal of parallel prerequisite branches**
4. **All slices too small for reliable claims**
5. **Top-line score movement inconsistent with unchanged category deltas and failure counts**

---

## 6. Baseline Comparison

## Score comparison
- **Baseline:** 0.91
- **Current:** 0.80
- **Delta:** **-0.11**

This is a clear regression on the headline metric.

## Failure-count comparison
- **Previous failures:** 2
- **Current failures:** 2

So while the score dropped, the **observed failure count did not increase** in the sampled distribution summary.

## Slice comparison
### `dag_violation`
- Previous rate: 0.0
- Current rate: 0.0
- Delta: 0.0

### `default`
- Previous rate: 1.0
- Current rate: 1.0
- Delta: 0.0

## Regression comparison
- **New regressions identified:** none
- **Fixes identified:** none

## Interpretation of baseline comparison
This is the most important comparison point:

- The overall metric regressed by **0.11**
- But **slice deltas are all 0.0**
- Failure count is **unchanged**
- Failure mix remains concentrated in the same category
- No new regressions or fixes were identified

That combination strongly suggests the score movement is **not a reliable indicator of the tested change’s effect**.

### Evidence-based conclusion
The run does **not show benchmark improvement**, but it also does **not demonstrate that the lifecycle fix caused harm**. The current sample is too small and too noisy to support attribution.

---

## 7. Next

## Recommended next experiment
The next experiment should **not** continue trying to infer the lifecycle hypothesis from this smoke sample. Instead, it should directly target the persistent failure mechanism that actually appeared in the data: **DAG-compliance failures**.

### Specific next steps
#### 1. Add strict graph-tool filtering
Prevent non-graph tools from being selected on graph-constrained tasks.

Concrete target:
- block tools such as `get_bank_maximum_loan_amount` when they are not part of the task’s valid graph

Expected effect:
- eliminate retrieval/planning contamination like the `apply_credit_card` failure

#### 2. Enforce full prerequisite-branch satisfaction
Before allowing terminal actions such as `transfer_funds`, require all branches in **AND-of-OR dependency structures** to be satisfied.

Concrete target:
- for tasks with multiple required prerequisite branches, ensure each branch has evidence of satisfaction before terminal execution

Expected effect:
- eliminate incomplete graph traversal like the `transfer_funds` failure

#### 3. Rerun on a larger DAG-focused benchmark
The current sample is too small.

Recommended design:
- run a **substantially larger DAG-focused sample**
- specifically include tasks with:
  - graph-constrained execution
  - OR prerequisites
  - AND-of-OR prerequisite structures
  - susceptibility to irrelevant tool contamination

#### 4. Separate lifecycle verification from task-quality evaluation
If the original goal remains lifecycle validation, instrument it directly.

Recommended additions:
- explicit telemetry for inner completion
- explicit telemetry for outer lifecycle return
- timeout and return-state logging
- per-task lifecycle outcome labels independent of task pass/fail

This avoids conflating:
- lifecycle correctness
with
- planner/executor DAG compliance

## Recommended decision for the next round
**EXPLORE**, not optimize for score alone.

The next round should test two things separately:
1. **Does the outer lifecycle reliably return after inner completion?**
2. **Do graph-compliance interventions reduce DAG violations?**

Those should be evaluated with separate success criteria.

---

# Final Summary

- **Experiment:** `verify-smoke-hangfix`
- **Hypothesis:** outer lifecycle returns after inner completion
- **Modification tested:** subprocess-completion escape hatch
- **Score:** **0.80**
- **Baseline:** **0.91**
- **Delta:** **-0.11**
- **Gate verdict:** **REJECT**
- **Signal strength:** **weak**
- **Observed failures:** 2, both `dag_violation`
- **New regressions:** none
- **Fixes:** none

## Bottom line
This experiment is a **REJECT** on score, but the result **does not support any conclusion about the lifecycle hypothesis**. The evidence instead points to **persistent DAG-compliance failures**:
- non-graph tool contamination
- incomplete prerequisite-branch satisfaction

## Best next move
Target DAG failure mechanisms directly, then rerun on a larger DAG-focused sample with explicit lifecycle instrumentation.
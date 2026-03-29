# Experiment Report: `mcpv2-smoke5`

## 1. Hypothesis

**Tested hypothesis:** `smoke-5 end-to-end validation after artifact-path fix`

**What was tested:**  
This experiment evaluated whether **MCP v2 can correctly read inner atlas-flow results after run completion** following an **artifact-path fix**.

**Why this mattered:**  
The purpose was to verify that the artifact-path correction resolved an end-to-end integration issue in post-run result consumption. If the fix worked and no new issues were introduced, the expectation was that the evaluation score would remain at or above baseline.

---

## 2. Modifications

### Intended modification
The experiment states that the change under test was an **artifact-path fix** affecting post-completion access to inner atlas-flow outputs.

### Exact changes made
The provided experiment record does **not include a code diff, config diff, or prompt diff**. Therefore, the only defensible statement is:

- **Code change:** artifact-path handling was modified so MCP v2 could read inner atlas-flow results after run completion.
- **Config changes:** not provided.
- **Prompt changes:** not provided.

### Evidence limitation
Because no patch, commit hash, config key changes, or prompt revisions were supplied, the implementation details of the fix cannot be independently enumerated in this report.

---

## 3. Results

## Primary outcome
- **Current score:** `0.80`
- **Baseline score:** `0.91`
- **Absolute delta:** `-0.11`
- **Relative delta vs baseline:** `-12.09%`

This is a negative movement of **0.11**, which is materially larger than the gate threshold noted in the verdict logic.

## Gate outcome
- **Verdict:** `REJECT`
- **Reason:** `Score did not improve: 0.9100 → 0.8000 (Δ=-0.1100, threshold=0.02).`

## Sample size
- **Total tasks evaluated:** `5`

This sample is very small. Since each task is worth `0.20` of the total score, a one-task swing materially changes the top-line metric.

## Per-category breakdown

### Category: `dag_violation`
- **Current failures:** `2`
- **Sample size:** `2`
- **Current failure rate:** `0.0` previous rate unavailable in slice data, but current sampled failures show both observed failures are in this category
- **Delta:** `0.0`
- **Reliable:** `false`

### Category: `default`
- **Current pass rate:** `1.0`
- **Sample size:** `3`
- **Delta:** `0.0`
- **Reliable:** `false`

## Failure classification breakdown
Observed failures split evenly across two pipeline-stage classifications:
- **retrieval_noise:** `1`
- **retrieval_miss:** `1`

## Signal strength
- **Signal strength:** `weak`

That assessment is supported by the tiny evaluation size (`n=5`) and the explicit note that all slices are **UNRELIABLE**.

---

## 4. Verdict

## REJECT

### Justification
This experiment should be **rejected** for the current decision cycle.

### Evidence
1. **Primary metric regressed**
   - Score dropped from `0.91` to `0.80`
   - Absolute delta: `-0.11`

2. **Gate explicitly failed**
   - Reported gate verdict is `REJECT`
   - Gate reason: score did not improve and missed threshold by a wide margin

3. **Hypothesis not supported by outcome**
   - The experiment aimed to validate that MCP v2 could correctly read inner atlas-flow results after the artifact-path fix
   - The observed failures were **not attributed to artifact-path handling**
   - Instead, both failures were **DAG-compliance / planning-retrieval failures**

4. **No evidence that the artifact-path fix improved user-visible performance**
   - Even if the path issue was fixed technically, the measured outcome did not improve
   - The current run does not justify promotion

### Important nuance
This is **not strong evidence that the artifact-path fix itself is harmful**. The analysis indicates the observed failures are likely from a different subsystem: **graph-constrained retrieval/planning**. But for release gating, the result is still a reject because measured performance is lower than baseline.

---

## 5. Failure Analysis

## Summary
There were **2 observed failures**, and **both were `dirgraph_violation` failures** under the broader category `dag_violation`.

This concentration is important:
- **100% of observed failures** came from DAG-compliance issues
- None of the sampled failures indicate the artifact-path fix as the direct cause

## Failure category 1: Retrieval noise

### Example: `apply_credit_card`
- **Task name:** `apply_credit_card`
- **Task label:** `apply_credit_card_v0`
- **Completed:** `true`
- **Passed:** `false`
- **Failure reason:** `dirgraph_violation`
- **Pipeline stage:** `retrieval_noise`

### Tool calls made
1. `internal_check_username_exist`
2. `get_bank_maximum_loan_amount`
3. `apply_credit_card`

### What happened
The agent correctly performed an allowed prerequisite check:
- `internal_check_username_exist`

But then it inserted an **irrelevant tool**:
- `get_bank_maximum_loan_amount`

After that it executed:
- `apply_credit_card`

### Why it failed
The graph allowed the action after satisfying an OR prerequisite over:
- `internal_check_username_exist`
- or `internal_get_database`

The extra tool `get_bank_maximum_loan_amount` was **not graph-permitted** for this path and caused a **graph compliance violation**.

### Expected action set
- `apply_credit_card`
- `internal_check_username_exist`
- `internal_get_database`

### Root cause
- **Insufficient filtering of non-graph tools during autoresearch/planning**

### Interpretation
This is not a missing prerequisite problem. It is a **tool-selection contamination** problem: the planner/retriever surfaced a semantically plausible but graph-illegal tool and the agent used it.

---

## Failure category 2: Retrieval miss

### Example: `transfer_funds`
- **Task name:** `transfer_funds`
- **Task label:** `transfer_funds_v0`
- **Completed:** `true`
- **Passed:** `false`
- **Failure reason:** `dirgraph_violation`
- **Pipeline stage:** `retrieval_miss`

### Tool calls made
1. `internal_check_username_exist`
2. `transfer_funds`

### What happened
The agent checked only one username, then called:
- `transfer_funds`

### Why it failed
The graph required an **AND** of two prerequisite branches:
- one branch validating **source-user existence**
- one branch validating **destination-user existence**

Each branch could be satisfied by an OR over:
- `internal_check_username_exist`
- or `internal_get_database`

The agent satisfied only **one of the two required branches** before acting.

### Expected action set
- `transfer_funds`
- `internal_check_username_exist`
- `internal_get_database`
- `internal_check_username_exist`

### Root cause
- **Incomplete coverage of parallel prerequisite branches in graph traversal**

### Interpretation
This is not noisy insertion of an irrelevant tool. It is **under-coverage of required prerequisites** before action execution.

---

## Failure mode summary

### Observed failure modes
- `baseline_drift`
- `shallow_reporting`
- `premature_abandonment`

### More concrete operational failure classes from sampled tasks
- **retrieval_noise:** irrelevant non-graph tool inserted
- **retrieval_miss:** only one of multiple required prerequisite branches covered

### System-level pattern
Both failures are DAG-related, but they differ mechanistically:
1. **Noise:** planner includes a forbidden but related tool
2. **Miss:** planner omits one required branch of execution

That means the dominant issue is not just “retrieval quality” in general; it is **graph-constrained planning correctness**.

---

## 6. Baseline Comparison

## Top-line comparison
- **Baseline:** `0.91`
- **Current:** `0.80`
- **Delta:** `-0.11`

This is a clear regression relative to baseline.

## Regression status
- **Metric improved:** `false`
- **Critical regression:** `false`
- **Regressions explicitly listed:** none
- **Fixes explicitly listed:** none

The experiment regressed on score, but the analysis does **not** identify a confirmed new systematic regression tied specifically to the artifact-path change. Instead, it suggests the score decline is likely due to persistent DAG-compliance weaknesses showing up in a tiny sample.

## Reliability caveat
The analysis explicitly states:
- all slices are **UNRELIABLE**
- `dag_violation` sample size = `2`
- `default` sample size = `3`
- total `n = 5`

Therefore:
- The measured drop is real for this run
- But it is **not robust enough** to conclude stable regression of the artifact-path fix itself

## Comparison limitations
- No prior-round failure list was provided
- Therefore, failure distribution shifts versus the previous round cannot be directly quantified

## Practical baseline takeaway
From a release and experiment-selection perspective:
- This run is **worse than baseline**
- The experiment should **not be accepted**
- The artifact-path fix did **not** produce measurable improvement in the tracked score
- The observed failures point elsewhere: **DAG-constrained retrieval/planning**

---

## 7. Next

## Recommended next experiment
The next experiment should **not** continue focusing on the artifact-path fix. The analysis recommendation is explicit:

> **Target DAG-compliance retrieval/planning, not the artifact-path fix.**

## Specific next investigation areas

### 1. Graph-constrained tool filtering
Prevent tools that are not permitted by the task graph from being considered during retrieval/planning.

**Why:**  
The `apply_credit_card` failure inserted `get_bank_maximum_loan_amount`, which was irrelevant to the allowed graph path.

**What to test next:**
- Restrict planner candidates to graph-allowed tools only
- Reject or down-rank semantically related but graph-illegal tools
- Add a pre-execution graph-validity check on the proposed action sequence

### 2. Explicit prerequisite-coverage checks for AND/OR branches
Add logic to verify all required branches are satisfied before allowing the final action.

**Why:**  
The `transfer_funds` failure satisfied only one of two required prerequisite branches.

**What to test next:**
- Represent prerequisite state explicitly
- Validate all AND branches are complete
- For OR branches, mark branch satisfied only when one legal option has actually executed
- Block terminal action execution if any required branch remains unsatisfied

### 3. Increase evaluation size
Run the next experiment on a substantially larger set.

**Why:**  
Current evidence is only `n=5`, and every slice is marked unreliable.

**Minimum practical improvement to methodology:**
- Expand beyond smoke-5
- Ensure category-level sample sizes are large enough to support stable conclusions

## Proposed next experiment statement
A strong next experiment would be:

**“Graph-compliance enforcement for retrieval/planning: tool filtering + prerequisite coverage validation on a larger eval set.”**

### Success criteria
- Eliminate non-graph tool insertion failures
- Eliminate premature action execution when parallel prerequisites are incomplete
- Recover score to at least baseline `0.91`
- Preferably show improvement above baseline by more than the `0.02` threshold

---

# Final Summary

## Hypothesis
Validate MCP v2 end-to-end result reading after the artifact-path fix.

## Modifications
Artifact-path handling was changed, but no exact code/config/prompt diff was provided.

## Results
- Score: `0.80`
- Baseline: `0.91`
- Delta: `-0.11`
- Failures: `2/5`, both `dag_violation`
- Failure classes: `1 retrieval_noise`, `1 retrieval_miss`

## Verdict
**REJECT**

## Why
The score regressed materially, and both observed failures were DAG-compliance issues rather than artifact-path issues.

## Next
Shift focus away from artifact-path validation and toward:
1. graph-constrained tool filtering
2. prerequisite-coverage enforcement for AND/OR branches
3. larger evaluation sets for reliable conclusions
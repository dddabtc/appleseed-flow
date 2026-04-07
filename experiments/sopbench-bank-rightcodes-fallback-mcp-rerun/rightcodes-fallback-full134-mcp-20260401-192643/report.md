# Experiment Report: `rightcodes-fallback-full134-mcp-20260401-192643`

## 1. Hypothesis

### What was tested
This experiment tested a **baseline full-134 recheck** using:

- **`right.codes` as the primary OpenAI-compatible endpoint**
- **`apiport` as fallback**
- **fresh inner and outer experiment directories** for isolation

The experiment was run under a new timestamped benchmark/project layout to avoid contamination from prior artifacts or state.

### Why it was tested
The goal was to determine whether endpoint routing through `right.codes` with `apiport` fallback could preserve or improve benchmark performance relative to the prior baseline while using a clean experiment environment. The broader intent was to validate whether infrastructure changes alone could support the full benchmark reliably.

### Formal hypothesis
Using `right.codes` as the primary endpoint, with `apiport` fallback and fresh isolated directories, would maintain or improve performance relative to the baseline score of **0.91** on the 134-task benchmark.

---

## 2. Modifications

### Execution approach
The experiment used:

- `experiment-mcp`
- `run_full_experiment`
- telescope: **`sopbench-bank.yaml`**
- artifacts layout from the benchmark setup
- injected runner and MCP `llm` credentials from:
  - **`sopbench-bank-full134-latestfailed10.yaml`**
- fresh benchmark name and project directory based on timestamp

### Exact change set
Relative to the baseline, the experiment changed multiple variables simultaneously:

1. **Primary endpoint changed**
   - Switched to **`right.codes`** as the primary OpenAI-compatible endpoint

2. **Fallback behavior added/used**
   - Configured **`apiport`** as fallback

3. **Directory isolation changed**
   - Used **fresh inner and outer experiment directories**

4. **Fresh run naming/layout**
   - New timestamped benchmark name:
     - `rightcodes-fallback-full134-mcp-20260401-192643`

### Important limitation in modification tracking
No code diff, prompt diff, or line-level config diff was provided in the experiment data. Therefore:

- **Code changes:** not evidenced
- **Prompt changes:** not evidenced
- **Config changes:** evidenced at the routing/environment level only:
  - endpoint selection
  - fallback behavior
  - experiment directory isolation
  - credential injection source

This matters because attribution is confounded: the regression cannot be assigned to a single cause.

---

## 3. Results

## Overall score
- **Current score:** `0.835820895522388`
- **Baseline:** `0.91`
- **Delta:** `-0.074179104477612`

### Pass/fail interpretation
From the raw analysis:

- **Benchmark size:** `134`
- **Current passes:** `112`
- **Current failures:** `22`
- **Baseline-implied passes:** `122`
- **Baseline-implied failures:** `12`

So this run produced:

- **10 fewer passes than baseline**
- **10 additional failures relative to baseline**

## Per-category / slice breakdown

### Slice: `default`
- **Sample size:** `134`
- **Current rate:** `0.8358`
- **Reliable:** `true`
- **Reported slice delta:** `0.0`

Important note: although the slice block reports `delta: 0.0`, the benchmark-level comparison clearly shows a **true regression of -0.074179104477612 vs baseline**. The slice output appears to reflect only the current run’s internal slice reporting, not the baseline comparison.

## Failure-class breakdown
Observed classification:

- **generation_error:** `8` sampled failures
- **retrieval_miss:** `0` sampled
- **retrieval_noise:** `0` sampled
- **data_gap:** `0` sampled
- **grounding_failure:** `0` sampled

### Systematic issue counts
- **unknown:** `19 failures (systematic)`
- **constraint_violation:** `3 failures (systematic)`

### Sampled failure mix
Across the 8 sampled failures:

- **dirgraph_violation:** `2`
- **agent_did_not_complete:** `3`
- **constraint_violation:** `3`

### Repeated task concentrations in sample
- `get_loan`: `3`
- `apply_credit_card`: `2`
- `close_account`: `1`
- `pay_loan`: `1`
- `transfer_funds`: `1`

This is evidence of clustered failure, not random dispersion.

---

## 4. Verdict

## REJECT

### Justification
The gate verdict was **REJECT**.

- **Gate reason:** Score did not improve
- **Baseline:** `0.9100`
- **Current:** `0.8358`
- **Delta:** `-0.0742`
- **Threshold referenced by gate:** `0.02`

This is a clear regression. On a 134-task benchmark, the run lost **10 passes** relative to the baseline-implied result. That magnitude is too large to treat as noise.

### Why not ACCEPT
Because the primary metric regressed materially.

### Why not EXPLORE as the formal verdict
Although the next step should be exploratory, the outcome of this specific experiment is still a rejection because it failed the benchmark objective and did not meet the baseline.

---

## 5. Failure Analysis

## Summary
The failure evidence points to **generation-side instability**, not retrieval problems.

### Key evidence
All sampled failures were classified as:

- **`generation_error`**

No sampled failures indicated:

- retrieval miss
- retrieval noise
- data gap
- grounding failure

Therefore, the current evidence does **not** support a retrieval-based diagnosis.

---

## Failure categories

### A. Repeated non-completion failures
#### Pattern
`get_loan` repeatedly failed with **`agent_did_not_complete`**

#### Examples
1. **`get_loan_v5`**
   - Error: `agent_did_not_complete`
   - Failure type: `generation`
   - Completed: `false`
   - Elapsed: `50.95s`

2. **`get_loan_v6`**
   - Error: `agent_did_not_complete`
   - Failure type: `generation`
   - Completed: `false`
   - Elapsed: `56.09s`

3. **`get_loan_v7`**
   - Error: `agent_did_not_complete`
   - Failure type: `generation`
   - Completed: `false`
   - Elapsed: `54.01s`

#### Interpretation
These failures are tightly clustered around **51–56 seconds**, suggesting a recurring completion/termination issue such as:

- timeout behavior
- endpoint instability
- malformed or truncated model output
- response-format noncompliance causing the runner not to finalize

This is one of the strongest concrete signals in the report.

---

### B. Structural plan/path failures
#### Pattern
`apply_credit_card` repeatedly failed with **`dirgraph_violation`**

#### Examples
1. **`apply_credit_card_v2`**
   - Error: `dirgraph_violation`
   - Completed: `true`
   - Elapsed: `19.74s`

2. **`apply_credit_card_v4`**
   - Error: `dirgraph_violation`
   - Completed: `true`
   - Elapsed: `17.47s`

#### Interpretation
The model completed the task flow but violated structural/path constraints. This suggests a planning or action-sequencing defect rather than a timeout. Because it repeated on the same task family, this is likely systematic.

---

### C. Constraint-handling failures
#### Pattern
Multiple tasks failed with **`constraint_violation`**

#### Examples
1. **`close_account_v1`**
   - Error: `constraint_violation`
   - Completed: `true`
   - Elapsed: `14.63s`

2. **`pay_loan_v3`**
   - Error: `constraint_violation`
   - Completed: `true`
   - Elapsed: `13.84s`

3. **`transfer_funds_v19`**
   - Error: `constraint_violation`
   - Completed: `true`
   - Elapsed: `34.94s`

#### Interpretation
These indicate the model is producing answers/actions that complete execution but violate task constraints. Since these occur across multiple tasks, the issue is broader than one task template and points to degraded instruction-following or policy adherence.

---

## Failure-mode assessment

### Detected failure modes
The analysis identified:

- `baseline_drift`
- `multi_variable_confusion`
- `shallow_reporting`
- `regression_ignorance`

### Evidence-based interpretation
- **baseline_drift:** supported by the large score drop
- **multi_variable_confusion:** strongly supported, because endpoint, fallback, and directory isolation all changed at once
- **shallow_reporting:** supported by lack of prior task-level failure inventory
- **regression_ignorance:** supported insofar as the experiment would be misread if only the current score were inspected without baseline attribution

---

## 6. Baseline Comparison

## Score comparison
- **Baseline score:** `0.91`
- **Current score:** `0.835820895522388`
- **Absolute delta:** `-0.074179104477612`

## Pass-count comparison
- **Baseline-implied passes:** `122 / 134`
- **Current passes:** `112 / 134`
- **Net regression:** `-10 passes`

## Failure-count comparison
- **Baseline-implied failures:** `12`
- **Current failures:** `22`
- **Net increase:** `+10 failures`

## Regression characterization
This is a **meaningful regression**, not a marginal one.

### Why
- The benchmark size is large enough (`n=134`) for a 10-pass drop to matter.
- Signal strength is reported as **moderate**.
- Failures are not randomly distributed; they cluster around repeated task families and repeated failure modes.

## What cannot be concluded
Exact task-by-task redistribution versus baseline cannot be computed because:

- **previous failure inventory was not provided**

That means we can confirm the aggregate regression, but we cannot say exactly which baseline failures were replaced by which new failures.

---

## 7. Next

## Recommended next experiment
Run a **tightly controlled A/B recheck** that isolates endpoint routing from every other variable.

### Why this is the right next step
The current experiment changed too many things at once:

1. primary endpoint
2. fallback behavior
3. fresh directory isolation

Because of this, the regression is real, but attribution is not.

## Required next experiment design

### A/B design
Run two experiments with identical benchmark, credentials, directories, prompts, and config except for endpoint routing.

#### Variant A
- Original/baseline endpoint configuration

#### Variant B
- `right.codes` primary
- same fallback policy as intended for production, but isolated and explicitly logged

### Controls that must remain fixed
- same 134-task set
- same prompt set
- same runner version
- same MCP version
- same credentials source
- same directory structure
- same timeout settings
- same artifact handling
- same benchmark seed/order, if applicable

## Data to collect next time
The next run must capture full evidence, not just summary scores:

1. **Full failure inventory**
   - all failed task IDs
   - error class
   - completion status
   - elapsed time

2. **Per-task traces**
   - model outputs
   - tool-call attempts
   - termination reason
   - response parsing/formatting outcomes

3. **Endpoint telemetry**
   - which endpoint served each request
   - whether fallback activated
   - latency by request
   - error/retry counts

4. **Timeout diagnostics**
   - especially for `get_loan` tasks near 51–56s

---

## Priority debug targets

### 1. `get_loan` non-completion cluster
Highest priority because it is repeated and time-patterned.

Investigate:
- timeout thresholds
- truncated streaming/output
- endpoint response termination
- parser waiting conditions
- fallback transitions

### 2. `apply_credit_card` dirgraph violations
Second priority because the same structural error repeated.

Investigate:
- planning/path generation
- action ordering
- schema/graph compliance
- whether endpoint changes alter tool-call formatting

### 3. Cross-task constraint violations
Third priority because they span multiple task families.

Investigate:
- instruction-following regression
- prompt formatting drift
- completion style changes under the new endpoint
- constraint parser sensitivity

---

## Final Conclusion

This experiment **did not validate** the hypothesis. The run scored **0.8358** versus a **0.91** baseline, a regression of **0.0742** equal to **10 fewer passes out of 134**. Sampled failures are concentrated in **generation_error** modes, especially:

- repeated `get_loan` non-completions,
- repeated `apply_credit_card` dirgraph violations,
- and multi-task constraint violations.

The result should be treated as a **rejected regression**, and the next step should be a controlled A/B recheck that isolates **endpoint routing** from all other changes.

---

## Canonical Final Decision

Verdict: REJECT
Reason: Score did not improve: 0.9100 → 0.8358 (Δ=-0.0742, threshold=0.02).
Next: Run a tightly controlled A/B recheck that isolates endpoint routing from all other variables, because the score dropped by 10 passes out of 134 (0.91 to 0.8358), which is too large to dismiss, but attribution is currently confounded by the change set itself: right.codes as primary endpoint, apiport fallback, and fresh inner/outer experiment directories. In that recheck, collect full failure inventories and traces, then prioritize debugging generation_error clusters first: (1) get_loan repeated agent_did_not_complete failures near 51-56s suggest timeout/termination or response-format instability, (2) apply_credit_card repeated dirgraph_violation suggests plan/path construction failure, and (3) constraint_violation cases in close_account/pay_loan/transfer_funds suggest systematic instruction or constraint handling regressions. Do not treat this as retrieval-related until evidence appears, because every sampled failure maps to generation_error.
Score: 0.8358
Baseline: 0.9100
Delta: -0.0742

# Experiment Report: `tg-smoke`

## 1. Hypothesis

**Tested hypothesis:**  
Increase the **per-task execution timeout** for the **`sopbench-bank-smoke-5`** benchmark to **120 seconds** so that transient startup delay or MCP/tool-latency does not cause avoidable failures during MCP v2 end-to-end validation.

**Why this was tested:**  
The proposed mechanism was that some smoke-benchmark failures were not true task failures, but artifacts of a timeout that was too short for startup overhead or temporary tool slowness. If true, increasing the timeout should reduce timeout-class failures and improve benchmark pass rate without changing prompts, model, retries, or task logic.

**Expected success criterion from the plan:**  
- Pass rate improvement of at least **+5 percentage points**
- No meaningful correctness regression
- Runtime increase ideally **≤ 25%**, or otherwise justified by pass-rate gain

## 2. Modifications

### Intended change
The experiment plan specified a **benchmark-local timeout override** for `sopbench-bank-smoke-5`, setting the per-task timeout to **120 seconds**.

### Exact change class
- **Config change only**
- **No prompt change**
- **No model change**
- **No retry-policy change**
- **No task-code-path change**
- **No global timeout-default change**

### Implementation scope
The plan called for modifying only the benchmark definition/config for `sopbench-bank-smoke-5`, using the repo’s existing timeout schema, e.g. one of:
- `runner.per_task_timeout_seconds: 120`
- `timeout_seconds: 120`
- `per_task_timeout: 120`
- Python/TypeScript equivalent config field

### Important limitation
The provided experiment data does **not** include:
- the actual file changed,
- the actual patch/diff,
- the prior timeout value,
- confirmation that the effective config resolved to 120 seconds.

So the modification is known only at the **intended design level**, not at the verified patch level.

## 3. Results

### Headline metric
- **Baseline score:** `0.91`
- **Experiment score:** `0.00`
- **Delta:** `-0.91`

### Gate result
- **Verdict from gate:** `REJECT`
- **Reason:** `Score did not improve: 0.9100 → 0.0000 (Δ=-0.9100, threshold=0.02).`

### Measurement integrity
The result is **not interpretable as a true model/benchmark regression**, because the analysis reports:
- **current_total_tasks = 0**
- **empty category results**
- **no sampled failures**
- **no recorded failed tasks**

This means the reported `0.00` score was produced with **zero executed or recorded tasks**. That is a measurement/pipeline failure, not valid evidence about the timeout hypothesis.

### Per-category breakdown
No category-level analysis is available:
- **slice_changes:** `{}`
- **failure_distribution_change:** no empirical distribution could be computed
- **per-category results:** empty

### Failure-distribution summary
Observed metadata states:
- prior baseline score: `0.91`
- current score: `0.00`
- current total tasks: `0`
- regressions count: `0`
- fixes count: `0`

This combination means there were **no evaluable task outcomes**, so there is no valid per-task or per-category breakdown to compare.

## 4. Verdict

## REJECT

### Justification
This experiment must be rejected for **two independent reasons**:

1. **It failed the explicit metric gate.**
   - Baseline: `0.91`
   - Experiment: `0.00`
   - Delta: `-0.91`
   - Required improvement threshold was positive; actual outcome was strongly negative.

2. **The run is operationally invalid as evidence.**
   - The experiment recorded **0 total tasks**
   - There were **no failures to classify**
   - There were **no category results**
   - Therefore the run does **not test the timeout hypothesis at all**

### Decision meaning
This is not a rejection of the timeout idea on causal grounds. It is a rejection of **this experimental round** because it produced **no usable benchmark execution data**.

## 5. Failure Analysis

### Primary failure mode: measurement/data-gap failure
The dominant issue in this round was not task failure, but **absence of task execution or absence of task recording**.

#### Evidence
- `score = 0.0`
- `current_total_tasks = 0`
- `sampled_failures = {}`
- `failure_classification = {}`
- `slice_changes = {}`
- empty category results

#### Interpretation
The benchmark did not yield observable outcomes for the intended 5-task smoke suite. Possible causes include:
- benchmark scheduling failure,
- task materialization failure,
- runner invocation mismatch,
- scorer ingestion failure,
- artifact parsing/reporting failure.

### Detected failure modes
The analysis explicitly flags:
- `baseline_drift`
- `shallow_reporting`
- `premature_abandonment`
- `regression_ignorance`

Of these, the most evidence-backed are:

#### 1. Shallow reporting
The system produced a top-line score but no supporting task-level evidence.

**Example from run output:**
- score reported as `0.0`
- but no categories, no failed tasks, no task count > 0

#### 2. Premature abandonment
The run appears to have terminated or failed before benchmark tasks were executed or persisted.

**Example from run output:**
- intended benchmark: 5-task smoke suite
- observed executed/recorded tasks: `0`

### Failure classes that could not be evaluated
Because no tasks ran, the following failure classes are unobservable in this round:
- timeout failures
- tool errors
- startup failures at task level
- malformed outputs
- correctness failures
- scoring mismatches on actual responses

### What this means for the timeout hypothesis
The hypothesis predicted that a longer timeout would reduce timeout-caused failures. This round produced **zero timeout evidence**:
- no timeout-failure counts,
- no task durations,
- no long-running task traces,
- no before/after timeout-boundary behavior.

So the experiment says **nothing reliable** about whether 120 seconds is better than the previous timeout.

## 6. Baseline Comparison

### Numeric comparison
- **Baseline:** `0.91`
- **Current:** `0.00`
- **Absolute delta:** `-0.91`
- **Relative drop:** effectively a complete collapse in reported score

### Regression status
Although the score delta is severe, the analysis reports:
- **regressions:** `[]`
- **regressions_count:** `0`

This is not contradictory. It indicates there were **no evaluated tasks on which to mark regressions**. The score collapse is therefore **confounded by missing evaluation data**, not a demonstrated behavioral regression on benchmark content.

### Comparison quality
The baseline comparison is **low validity** because:
- baseline had meaningful evaluable output (`0.91`)
- current run had **n = 0 tasks**
- slices were all implicitly empty
- no failure distribution comparison was possible

### Practical conclusion vs baseline
The current round is **worse than baseline operationally** because it failed to produce measurable benchmark results. However, it is **not valid evidence** that the timeout increase harms task quality.

## 7. Next

### Immediate next experiment
The next experiment should **not** be another timeout tweak. First, validate the benchmark pipeline so the smoke suite actually runs and records the intended tasks.

### Required next investigation
1. **Verify benchmark scheduling**
   - Confirm that `sopbench-bank-smoke-5` resolves to exactly **5 tasks**
   - Check benchmark registry/config lookup
   - Ensure no naming mismatch or empty suite expansion

2. **Verify task materialization**
   - Confirm the runner instantiates the smoke tasks before execution
   - Inspect logs/artifacts for task enumeration count

3. **Verify scorer ingestion**
   - Confirm outputs are written where the scorer expects them
   - Confirm result JSON/metadata is non-empty
   - Confirm scoring does not silently convert missing artifacts into score `0.0`

4. **Verify effective timeout config**
   - Print effective config for `sopbench-bank-smoke-5`
   - Confirm timeout resolves to **120 seconds**
   - Record the previous timeout value for proper before/after comparison

5. **Re-run a valid A/B comparison**
   - Baseline: original timeout
   - Treatment: 120-second timeout
   - Minimum: **5 runs each**
   - Preferred: **10 runs each**
   - Capture:
     - task-level pass/fail
     - timeout-specific failure counts
     - per-task runtime
     - total wall-clock runtime
     - failure reason mix

### Recommended next experiment statement
**Next experiment:** rerun `tg-smoke` only after pipeline validation confirms a nonzero task count and proper scorer ingestion, then compare baseline timeout vs `120s` timeout on the same 5-task smoke suite.

### Concrete success condition for the next round
Do not evaluate the timeout hypothesis again until the run satisfies:
- **total_tasks = 5** per run,
- non-empty category/task outputs,
- explicit effective timeout confirmation,
- valid score artifacts.

---

## Final Summary

- **Hypothesis:** increasing `sopbench-bank-smoke-5` timeout to `120s` would reduce avoidable timeout failures.
- **Observed result:** `0.91 → 0.00` (`Δ = -0.91`)
- **Critical caveat:** the experiment recorded **0 tasks**, so the result is operationally invalid as evidence about the timeout change.
- **Final verdict:** **REJECT**
- **Reason:** failed gate numerically and, more importantly, the run did not execute/record the intended benchmark tasks.
- **Next step:** fix benchmark execution/scoring pipeline first, then rerun a controlled baseline-vs-120s comparison.
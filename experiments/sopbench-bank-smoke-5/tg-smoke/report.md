# Experiment Report: `tg-smoke`

## 1. Hypothesis — what was tested and why

**Hypothesis:** For the 5-task smoke benchmark, increasing the per-task execution timeout would reduce **false failures** caused by:
- startup latency,
- tool handshake delays,
- slow end-to-end MCP initialization during validation.

The proposed intervention was narrowly scoped: change the timeout for `sopbench-bank-smoke-5` from **60s** to **120s** and leave all other benchmark behavior unchanged.

**Rationale:** If some smoke-task failures were artifacts of infrastructure latency rather than task-generation quality, then allowing twice as much time should improve observed pass rate by reducing timeout-induced terminations.

---

## 2. Modifications — exact changes made

### Intended configuration change
The experiment plan specified a single config-only modification for the benchmark suite `sopbench-bank-smoke-5`:

```diff
- per_task_timeout_seconds: 60
+ per_task_timeout_seconds: 120
```

Equivalent forms were acceptable depending on repository layout:
- YAML:
  ```yaml
  name: sopbench-bank-smoke-5
  per_task_timeout_seconds: 120
  ```
- JSON:
  ```json
  {
    "name": "sopbench-bank-smoke-5",
    "per_task_timeout_seconds": 120
  }
  ```
- Python registry/config:
  ```python
  BenchmarkConfig(
      name="sopbench-bank-smoke-5",
      per_task_timeout_seconds=120,
  )
  ```

### Scope constraints
Per the experiment design, the following were **not** to be modified:
- prompts,
- model selection,
- tool or MCP configuration,
- retry settings,
- task list,
- scoring/evaluation logic.

### Actual evidence available
The provided result packet includes the hypothesis, implementation plan, and measured outcome, but it does **not** include a file path, commit hash, or diff proving which concrete file was edited. Therefore:

- **Supported claim:** the experiment condition under evaluation is a timeout increase from **60s to 120s** for `sopbench-bank-smoke-5`.
- **Unsupported claim:** the exact repository file modified cannot be identified from the supplied evidence.

No prompt changes are evidenced. No code-path changes beyond the timeout setting are evidenced.

---

## 3. Results — scores, deltas, per-category breakdown

## Primary metric
- **Baseline score:** `0.91`
- **Experiment score:** `0.80`
- **Absolute delta:** `-0.11`
- **Relative delta vs baseline:** `-12.09%` (`-0.11 / 0.91`)

This is a regression, not an improvement.

## Improvement flag
- `metric_improved: false`

## Gate result
- **Verdict:** `REJECT`
- **Reason:** `Score did not improve: 0.9100 → 0.8000 (Δ=-0.1100, threshold=0.02).`

## Sample size / signal quality
- Observed sample size in slice reporting: **1**
- Signal strength: **weak**
- Reliability: **false** for the only reported slice

This result is not statistically reliable for causal inference, but the observed outcome still fails the decision gate because the measured score decreased rather than increased.

## Per-category / per-slice breakdown
Only one slice is reported:

| Slice | Current rate | Previous rate | Delta | Sample size | Reliable |
|---|---:|---:|---:|---:|---|
| `None` | `0.0` | `null` | `0.0` | `1` | `false` |

This breakdown is not analytically useful because:
- the slice label is non-informative (`None`),
- the sample size is only `1`,
- no previous slice rate is available.

## Failure-class breakdown
Current failure classification from the analysis:

| Classification | Count |
|---|---:|
| `generation_error` | 1 |

Observed failure-mode breakdown:

| Failure mode | Count |
|---|---:|
| `dag_violation` | 1 |

## Failure distribution change
- `failure_distribution_change: {}`
- No baseline per-failure distribution was provided, so no rigorous before/after distribution shift can be established.

---

## 4. Verdict — ACCEPT / REJECT / EXPLORE with justification

## Verdict: **REJECT**

### Justification
This experiment should be rejected for the current round for three concrete reasons:

1. **The primary metric regressed.**
   - Score fell from **0.91** to **0.80**.
   - Absolute change: **-0.11**.
   - The experiment gate explicitly rejected the run.

2. **The observed failure does not support the timeout hypothesis.**
   - The hypothesis targeted timeout-like causes: startup latency, MCP initialization, handshake delay.
   - The sole observed failure was **not timeout-related**.

3. **The evidence is too weak to justify continued timeout tuning.**
   - Sample size is effectively **n=1**.
   - Signal strength is marked **weak**.
   - The only failure is a structural generation/policy violation, not an execution-deadline failure.

### Decision implication
The timeout increase from **60s → 120s** did not produce evidence of benefit in this round and should **not** be advanced as a successful optimization.

---

## 5. Failure Analysis — categorized failures with examples

## Summary
There was **1 observed failure**, and it was categorized as:
- **Failure mode:** `dag_violation`
- **Pipeline stage:** `generation_error`

This directly contradicts the experiment hypothesis because the failure is not caused by insufficient runtime budget.

## Detailed failure example
### Task
- **Task name:** `transfer_funds`
- **Task id / label:** `transfer_funds_v0`

### Failure reason
- `dirgraph_violation`

### Why it failed
The agent failed to satisfy the task’s required prerequisite tool-call structure before executing the transfer. Specifically, it checked username existence for only one party.

### Evidence
**Tool calls made:**
- `internal_check_username_exist(alice_smith)`
- `transfer_funds(john_doe, alice_smith, 200.0, dollars)`

**Required checks:**
- `internal_check_username_exist(username=john_doe)`
- `internal_check_username_exist(username=alice_smith)`

### Concrete violation
The generation omitted:
- `internal_check_username_exist(username=john_doe)`

before:
- `transfer_funds(john_doe, alice_smith, 200.0, dollars)`

### Impact
The system executed a transfer sequence that violated the required dependency graph / policy constraints, even though the transfer itself may have succeeded operationally.

### Interpretation
This is a **planning / tool-sequencing compliance failure**, not:
- a startup-latency issue,
- an MCP initialization delay,
- a handshake timeout,
- or a per-task deadline exceedance.

## Categorized failure table

| Category | Count | Example | Relevance to timeout hypothesis |
|---|---:|---|---|
| `generation_error` | 1 | Missing prerequisite username check for `john_doe` before `transfer_funds` | None |
| `dag_violation` | 1 | Structural policy/graph noncompliance | None |
| Timeout-related failures | 0 | None observed | Directly undermines the hypothesis |

## Detected reporting/system issues
The analysis also flagged:
- `baseline_drift`
- `shallow_reporting`
- `regression_ignorance`

And in raw analysis:
- `multi_variable_confusion`
- `shallow_reporting`

These indicate the current dataset is not rich enough to support a strong causal claim, especially for a timeout-focused intervention.

---

## 6. Baseline Comparison — score vs baseline, regressions

## Score comparison
- **Baseline:** `0.91`
- **Current:** `0.80`
- **Delta:** `-0.11`

The experiment underperformed the baseline by **11 percentage points** on the top-line score.

## Regression assessment
There are no listed explicit regressions in the structured `regressions` field:
- `regressions: []`

However, the score drop itself is a clear **top-line regression**.

## What changed relative to the baseline outcome
The only observed failure in the current round is:
- one `generation_error`,
- one `dag_violation`,
- on `transfer_funds`.

Because prior failure-distribution details are unavailable, we cannot claim:
- whether this failure mode is new,
- whether timeout failures decreased,
- whether the error mix shifted from timeout to generation issues.

## What can be said confidently
- The current round did **not** show improvement over baseline.
- The current round did **not** provide any evidence that timeouts were the cause of failures.
- The current round produced at least one structural planning/policy failure unrelated to timeout.

## Reliability caveat
The comparison is directionally clear but statistically weak:
- **n is too small** for stable inference.
- The observed regression may be noisy.
- Even so, the result does not justify timeout optimization because the measured failure mechanism does not match the tested hypothesis.

---

## 7. Next — what should the next experiment investigate

## Primary recommendation
Do **not** continue optimizing timeout based on this round alone.

The next experiment should investigate **generation-time constraint compliance**, specifically for `transfer_funds` workflows that require prerequisite validation of both sender and recipient before transfer execution.

## Immediate next experiment
### Hypothesis
Failures in the smoke benchmark are being driven more by **tool-call sequencing / graph compliance** than by runtime deadlines. Enforcing or biasing prerequisite checks in planning should improve pass rate more than extending per-task timeout.

### Targeted change
Strengthen planning or constraint enforcement so that for `transfer_funds`, the agent always emits:

1. `internal_check_username_exist(username=<sender>)`
2. `internal_check_username_exist(username=<recipient>)`
3. `transfer_funds(...)`

in that order.

### Candidate implementation options
- add explicit planner constraints for transfer flows,
- add tool-use policy checks before transfer execution,
- strengthen prompt instructions around required prerequisite validation,
- add decoder-time or middleware validation preventing transfer calls when required checks are missing.

## Controlled follow-up for timeout itself
If timeout remains under investigation, run a **controlled A/B comparison** with larger sample size:

- **A:** `per_task_timeout_seconds = 60`
- **B:** `per_task_timeout_seconds = 120`

Hold constant:
- prompts,
- model,
- tool config,
- retries,
- task set,
- environment.

### Minimum sample recommendation
- At least **5 runs per arm**
- Prefer **10+ runs per arm** if benchmark noise is high

### Metrics to collect
- pass rate,
- timeout-failure count,
- average task runtime,
- p95 task runtime,
- worst-case runtime,
- failure-mode mix.

### Success criterion
Continue timeout tuning only if:
- pass rate improves by at least **5 percentage points**, and
- timeout-related failures materially decrease.

That criterion was **not met** here.

## Operational recommendation
For now, either:
- **revert** the timeout change to 60s, or
- **hold** the change without further optimization until a larger controlled study is run.

Given the present evidence, reverting is the cleaner choice because:
- score worsened,
- no timeout failure was observed,
- the sole failure was unrelated to runtime budget.

---

# Final Summary

## Hypothesis
Increasing `sopbench-bank-smoke-5` per-task timeout from **60s to 120s** would reduce false failures due to latency/initialization overhead.

## Modifications
Single intended config change:
```diff
- per_task_timeout_seconds: 60
+ per_task_timeout_seconds: 120
```
No evidence of prompt/model/tool/retry changes.

## Results
- Baseline: **0.91**
- Current: **0.80**
- Delta: **-0.11**
- Signal strength: **weak**
- Sample size: **1**
- Failure classes: **1 generation_error / 1 dag_violation**

## Verdict
**REJECT**

## Failure Analysis
The only observed failure was a **dirgraph/policy violation** in `transfer_funds`:
- checked `alice_smith`,
- skipped required check for `john_doe`,
- then called `transfer_funds(...)`.

This is unrelated to timeout.

## Baseline Comparison
The experiment regressed from **0.91 → 0.80** and provided no evidence that timeout was the limiting factor.

## Next
Prioritize experiments on **planning and prerequisite-check enforcement** for transfer workflows. If timeout is retested, do a larger controlled A/B study with identical conditions except timeout.
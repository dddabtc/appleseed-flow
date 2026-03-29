# clean-smoke Design

## Hypothesis
Raise the per-task execution timeout to reduce false failures caused by MCP v2 startup, tool handshake, or network jitter in the 5-task smoke benchmark.

## Approach
## Implementation plan: Increase end-to-end timeout for smoke tasks

This plan assumes the benchmark suite has:
- a benchmark definition for `sopbench-bank-smoke-5`
- a runner config or task spec where per-task timeout is set
- result logging with task runtime and pass/fail outcome

If naming differs slightly in your repo, use the grep commands below to locate the exact file.

---

# 1. Specific files to modify

Modify only the benchmark config for `sopbench-bank-smoke-5`.

## Primary target
Look for one of these files:

- `benchmarks/sopbench-bank-smoke-5.yaml`
- `benchmarks/sopbench-bank-smoke-5.json`
- `configs/benchmarks/sopbench-bank-smoke-5.yaml`
- `configs/sopbench-bank-smoke-5.yaml`
- `suites/sopbench-bank-smoke-5.yaml`

## If timeout is inherited from a shared suite file
You may also need to modify or override in one of:

- `benchmarks/_base.yaml`
- `configs/runner.yaml`
- `configs/benchmark_defaults.yaml`
- `src/runner/config.ts`
- `src/runner/config.py`

But the hypothesis explicitly says **for `sopbench-bank-smoke-5` only**, so prefer a benchmark-local override rather than changing global defaults.

## Files to inspect but not modify unless necessary
- result schema / reporting:
  - `src/runner/results.ts`
  - `src/runner/results.py`
  - `src/runner/executor.ts`
  - `src/runner/executor.py`
- CI or invocation scripts:
  - `scripts/run_benchmark.sh`
  - `Makefile`
  - `.github/workflows/benchmarks.yml`

These are only to confirm the benchmark is loading the intended config.

---

# 2. Exact changes to make

## Step A: Find the current timeout key name
Search for the smoke benchmark and timeout field:

```bash
grep -R "sopbench-bank-smoke-5" .
grep -R "timeout" benchmarks configs src scripts .
grep -R "per_task_timeout" .
grep -R "task_timeout" .
grep -R "execution_timeout" .
grep -R "timeout_seconds" .
```

Use the existing field name already used by the runner. Common variants:

- `timeout_seconds`
- `per_task_timeout_seconds`
- `task_timeout_seconds`
- `execution_timeout_sec`

---

## Step B: Add a benchmark-specific override
Set the timeout to **2x the current value**, e.g. `120` if current is `60`.

### Example YAML change
If file is `benchmarks/sopbench-bank-smoke-5.yaml`:

```yaml
name: sopbench-bank-smoke-5
tasks:
  - ...
runner:
  timeout_seconds: 120
```

If there is already a runner block:

```yaml
runner:
  timeout_seconds: 60
```

change to:

```yaml
runner:
  timeout_seconds: 120
```

---

### Example JSON change
If file is `benchmarks/sopbench-bank-smoke-5.json`:

```json
{
  "name": "sopbench-bank-smoke-5",
  "runner": {
    "timeout_seconds": 120
  }
}
```

If current value is 60, replace it with 120.

---

### Example if config uses flat fields
Before:

```yaml
name: sopbench-bank-smoke-5
timeout_seconds: 60
```

After:

```yaml
name: sopbench-bank-smoke-5
timeout_seconds: 120
```

---

### Example if timeout is inherited from a suite default
If `sopbench-bank-smoke-5` currently inherits from a base config and has no local timeout, add an override only in the smoke benchmark file:

Before:

```yaml
name: sopbench-bank-smoke-5
inherits: benchmark_defaults
```

After:

```yaml
name: sopbench-bank-smoke-5
inherits: benchmark_defaults
timeout_seconds: 120
```

or:

```yaml
name: sopbench-bank-smoke-5
inherits: benchmark_defaults
runner:
  timeout_seconds: 120
```

Use the repo’s existing schema.

---

## Step C: Do not change anything else
Per the hypothesis, do **not** modify:
- retries
- prompts
- model
- tool selection
- parallelism
- temperature or sampling params

No prompt text changes are required.

---

## Step D: Optional safety comment
If comments are allowed in the config format, add a short rationale.

```yaml
runner:
  timeout_seconds: 120  # Increased for sopbench-bank-smoke-5 only to reduce timeout-related false failures
```

---

# 3. Order of operations

## 1. Locate the benchmark config and timeout field
Run:

```bash
grep -R "sopbench-bank-smoke-5" benchmarks configs src .
grep -R "timeout_seconds\|task_timeout\|per_task_timeout\|execution_timeout" benchmarks configs src .
```

Document:
- benchmark config file path
- current timeout value
- exact config key name

---

## 2. Confirm current baseline behavior
Before changing anything, run a baseline for comparison.

Example:

```bash
./scripts/run_benchmark.sh sopbench-bank-smoke-5
```

or:

```bash
make benchmark BENCHMARK=sopbench-bank-smoke-5
```

Capture:
- total pass rate
- per-task pass/fail
- failure reasons
- median runtime
- p90 runtime
- number of timeout failures specifically

Store this as baseline, e.g.:
- `artifacts/baseline/sopbench-bank-smoke-5-before-timeout-change.json`
- `artifacts/baseline/sopbench-bank-smoke-5-before-timeout-change.csv`

---

## 3. Edit only the smoke benchmark config
Update the timeout from current default to 2x current value.

Example git diff:

```diff
diff --git a/benchmarks/sopbench-bank-smoke-5.yaml b/benchmarks/sopbench-bank-smoke-5.yaml
index abc1234..def5678 100644
--- a/benchmarks/sopbench-bank-smoke-5.yaml
+++ b/benchmarks/sopbench-bank-smoke-5.yaml
@@ -4,7 +4,7 @@ name: sopbench-bank-smoke-5
 runner:
-  timeout_seconds: 60
+  timeout_seconds: 120
```

---

## 4. Validate config syntax
Depending on repo tooling:

```bash
yamllint benchmarks/sopbench-bank-smoke-5.yaml
```

or:

```bash
python -c "import yaml,sys; yaml.safe_load(open('benchmarks/sopbench-bank-smoke-5.yaml'))"
```

or for JSON:

```bash
jq . benchmarks/sopbench-bank-smoke-5.json >/dev/null
```

---

## 5. Dry-run the benchmark config load
Use whatever command prints resolved config.

Examples:

```bash
./scripts/run_benchmark.sh sopbench-bank-smoke-5 --dry-run
```

or:

```bash
python -m src.runner --benchmark sopbench-bank-smoke-5 --dry-run --print-config
```

Verify the resolved timeout is `120`.

---

## 6. Run the experiment
Run enough repetitions to reduce noise. Since this is a 5-task smoke benchmark, run at least 10 repetitions if feasible.

Examples:

```bash
for i in $(seq 1 10); do
  ./scripts/run_benchmark.sh sopbench-bank-smoke-5 --run-id timeout120-$i
done
```

If there is built-in repeat support:

```bash
./scripts/run_benchmark.sh sopbench-bank-smoke-5 --repetitions 10
```

---

## 7. Compare against baseline
Compute:
- pass rate delta
- timeout failure count delta
- median runtime delta
- p90 runtime delta
- task-level completion delta

Decision rule from hypothesis:
- keep if pass rate improves by at least 5 percentage points without unacceptable runtime increase
- rollback if pass rate improvement is <5 points or median runtime increases >50% without corresponding accuracy gain

---

# 4. How to verify the change was applied correctly

Verification should happen at 4 levels.

## A. Static config verification
Open the benchmark file and confirm only the timeout value changed.

Example:

```bash
git diff -- benchmarks/sopbench-bank-smoke-5.yaml
```

Expected:
- only one line changed
- timeout doubled
- no changes to prompt/model/tool fields

---

## B. Resolved runtime config verification
Run a config print or dry-run and verify the effective value.

Example expected output:

```text
Benchmark: sopbench-bank-smoke-5
Resolved runner config:
  timeout_seconds: 120
  retries: 0
  model: <unchanged>
  tools: <unchanged>
```

If the runner doesn’t support printing config, add a debug log temporarily only if absolutely necessary, but avoid code changes if possible.

---

## C. Runtime behavior verification
Run a task that previously timed out around the old threshold. Confirm:
- it is allowed to continue beyond the previous timeout boundary
- it terminates only at the new threshold if still unfinished

Look for log lines like:

```text
Starting task X with timeout=120s
```

or timeout enforcement messages:

```text
Task exceeded timeout after 120.0s
```

If logs currently don’t show timeout value, confirm via resolved config or process arguments.

---

## D. Results verification
In experiment output, verify:
- fewer failures with failure reason `timeout`
- no changes in retry count
- no changes in prompt/model metadata

Example checks:

```bash
jq '.results[] | {task_id, status, failure_reason, runtime_seconds}' artifacts/results/*.json
```

or:

```bash
grep -R "timeout" artifacts/results/
```

---

# 5. What to monitor during the experiment

Monitor both effectiveness and side effects.

## Primary success metrics
1. **Pass rate**
   - Main KPI
   - Compare baseline vs changed config
   - Target: +5 percentage points minimum to justify keeping the change
   - Expected upside: +10 to +25 points if failures were timeout-related

2. **Task completion rate**
   - Fraction of tasks reaching a terminal scored state rather than timing out
   - Especially useful if pass rate doesn’t fully capture partial improvements

3. **Timeout failure count**
   - Count and percentage of failures with reason:
     - `timeout`
     - `deadline_exceeded`
     - `task_timeout`
   - This should decrease if hypothesis is correct

---

## Secondary runtime metrics
4. **Median runtime**
   - Must not increase by more than 50% without accuracy gains
   - Important for rollback decision

5. **p90 / max runtime**
   - Detect long-tail regressions
   - A few tasks may now run much longer before failing

6. **Total benchmark wall-clock time**
   - Particularly important in CI
   - If smoke suite is gating merges, total pipeline delay matters

---

## Quality guardrails
7. **Score/accuracy on tasks that already passed before**
   - Ensure no quality degradation
   - Timeout changes should not alter outputs, but verify anyway

8. **Failure reason mix**
   - Timeouts may drop, but watch whether they become:
     - tool handshake failures
     - MCP startup errors
     - network errors
     - parsing failures
   - This helps determine whether timeout was masking another root cause

---

## Infrastructure/tooling signals
9. **MCP v2 startup time**
   - If logged, capture startup latency per task
   - Helps confirm timeout was consumed by initialization overhead

10. **Tool handshake latency**
   - If available in logs/telemetry

11. **Network latency / transient error rate**
   - If accessible from runner logs or transport metrics

---

## Suggested experiment tracking table
For each run, record:

| run_id | benchmark | timeout_s | pass_rate | completion_rate | timeout_failures | median_runtime_s | p90_runtime_s | total_wall_time_s | notes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| baseline-1 | sopbench-bank-smoke-5 | 60 | ... | ... | ... | ... | ... | ... | ... |
| timeout120-1 | sopbench-bank-smoke-5 | 120 | ... | ... | ... | ... | ... | ... | ... |

---

# Concrete example end state

If your benchmark file is `benchmarks/sopbench-bank-smoke-5.yaml` and current timeout is 60, the final file should look like:

```yaml
name: sopbench-bank-smoke-5

runner:
  timeout_seconds: 120  # Increased from 60s for smoke benchmark only

tasks:
  - bank-task-1
  - bank-task-2
  - bank-task-3
  - bank-task-4
  - bank-task-5
```

Nothing else in that file should change.

---

# Rollback procedure

If results do not meet the threshold:
- revert the timeout to the previous value

Example:

```bash
git revert <commit-sha>
```

or manually:

```diff
-  timeout_seconds: 120
+  timeout_seconds: 60
```

Then rerun a short confirmation benchmark to ensure behavior matches baseline.

---

# Final checklist

- [ ] Located `sopbench-bank-smoke-5` config file
- [ ] Confirmed current timeout value
- [ ] Doubled timeout only for this benchmark
- [ ] Did not change retries, prompts, model, or tools
- [ ] Validated config syntax
- [ ] Verified resolved config shows new timeout
- [ ] Collected baseline results
- [ ] Ran repeated post-change experiments
- [ ] Compared pass rate, timeout failures, and runtime
- [ ] Rolled back if criteria were not met

If you want, I can also turn this into a PR-ready diff template or a runbook with exact commands for a Python- or TypeScript-based benchmark runner.

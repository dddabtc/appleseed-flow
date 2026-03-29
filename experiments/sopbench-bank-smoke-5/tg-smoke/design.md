# tg-smoke Design

## Hypothesis
For the 5-task smoke benchmark, raise the execution timeout to reduce false failures caused by startup latency, tool handshake delays, or slow end-to-end MCP initialization during validation.

## Approach
# Implementation Plan: Increase per-task timeout from 60s to 120s

## Objective
Change only the smoke benchmark runner configuration for `sopbench-bank-smoke-5` so that `per_task_timeout_seconds` is increased from `60` to `120`, with no other behavioral changes.

---

## 1. Specific files to modify

You should update the benchmark definition/configuration file that declares the `sopbench-bank-smoke-5` suite.

### Primary target
Modify whichever of these exists in your repo:

- `benchmarks/sopbench-bank-smoke-5.yaml`
- `benchmarks/suites/sopbench-bank-smoke-5.yaml`
- `configs/benchmarks/sopbench-bank-smoke-5.yaml`
- `configs/sopbench-bank-smoke-5.json`
- `benchmark_registry.py`
- `runner/config.py`
- `benchmarks.py`

### Likely pattern to search for
Search for the benchmark name and the timeout field:

```bash
rg "sopbench-bank-smoke-5|per_task_timeout_seconds|timeout_seconds" .
```

### Expected file to change
In most repos, this will be one of:

- A YAML/JSON suite config containing:
  - `name: sopbench-bank-smoke-5`
  - `per_task_timeout_seconds: 60`
- A Python registry entry such as:
  - `per_task_timeout_seconds=60`

### Do not modify
Leave all of the following unchanged:

- prompts
- model selection
- tool/MCP configuration
- retry settings
- task list
- scoring/evaluation logic

---

## 2. Exact changes to make

## Case A: YAML config

If the benchmark is defined in YAML, change:

```yaml
name: sopbench-bank-smoke-5
per_task_timeout_seconds: 60
```

to:

```yaml
name: sopbench-bank-smoke-5
per_task_timeout_seconds: 120
```

### Full example
Before:

```yaml
name: sopbench-bank-smoke-5
description: 5-task smoke benchmark for bank workflows
tasks:
  - task_1
  - task_2
  - task_3
  - task_4
  - task_5
per_task_timeout_seconds: 60
retry_policy:
  max_retries: 0
model: some-model
```

After:

```yaml
name: sopbench-bank-smoke-5
description: 5-task smoke benchmark for bank workflows
tasks:
  - task_1
  - task_2
  - task_3
  - task_4
  - task_5
per_task_timeout_seconds: 120
retry_policy:
  max_retries: 0
model: some-model
```

---

## Case B: JSON config

Before:

```json
{
  "name": "sopbench-bank-smoke-5",
  "per_task_timeout_seconds": 60
}
```

After:

```json
{
  "name": "sopbench-bank-smoke-5",
  "per_task_timeout_seconds": 120
}
```

---

## Case C: Python benchmark registry/config

Before:

```python
BenchmarkConfig(
    name="sopbench-bank-smoke-5",
    per_task_timeout_seconds=60,
    retry_policy=RetryPolicy(max_retries=0),
)
```

After:

```python
BenchmarkConfig(
    name="sopbench-bank-smoke-5",
    per_task_timeout_seconds=120,
    retry_policy=RetryPolicy(max_retries=0),
)
```

---

## Case D: Central config map/dictionary

Before:

```python
BENCHMARKS = {
    "sopbench-bank-smoke-5": {
        "per_task_timeout_seconds": 60,
    }
}
```

After:

```python
BENCHMARKS = {
    "sopbench-bank-smoke-5": {
        "per_task_timeout_seconds": 120,
    }
}
```

---

## Optional but recommended: add an experiment note
If your repo tracks experiment rationale in comments or changelog, add a brief comment next to the change.

Example:

```yaml
per_task_timeout_seconds: 120  # Increased from 60s to reduce timeout-related false failures in smoke validation
```

or

```python
per_task_timeout_seconds=120,  # Increased from 60s for smoke benchmark timeout experiment
```

Do this only if comments are standard in that file.

---

## 3. Order of operations

## Step 1: Locate the effective config source
Run:

```bash
rg "sopbench-bank-smoke-5|per_task_timeout_seconds|timeout_seconds" .
```

Confirm which file actually defines the benchmark and which config path is loaded by the runner.

If multiple hits appear:
- prefer the file referenced by the benchmark loader
- verify there is not an override in environment-specific config

---

## Step 2: Update the timeout value
Change only the `per_task_timeout_seconds` value for `sopbench-bank-smoke-5` from `60` to `120`.

Do not change:
- benchmark name
- task count
- retry values
- prompt text
- model/tool settings

---

## Step 3: Validate formatting and config parsing
Depending on file type:

### YAML
```bash
python -c "import yaml,sys; yaml.safe_load(open('path/to/file.yaml')); print('OK')"
```

### JSON
```bash
python -m json.tool path/to/file.json > /dev/null && echo OK
```

### Python
```bash
python -m py_compile path/to/file.py && echo OK
```

---

## Step 4: Confirm the runner resolves the new timeout
Use the benchmark runner in dry-run, inspect, or config-print mode if available.

Examples:

```bash
python -m benchmark_runner show-config sopbench-bank-smoke-5
```

or

```bash
python -m benchmark_runner run sopbench-bank-smoke-5 --dry-run
```

or

```bash
python scripts/run_benchmark.py --benchmark sopbench-bank-smoke-5 --print-config
```

You want output that clearly shows:

```text
per_task_timeout_seconds: 120
```

If there is no such mode, add a temporary debug print locally or inspect the loaded config in Python.

Example:

```python
cfg = load_benchmark_config("sopbench-bank-smoke-5")
print(cfg.per_task_timeout_seconds)
```

Expected output:

```text
120
```

---

## Step 5: Run a single verification benchmark execution
Run one invocation of the smoke suite:

```bash
python scripts/run_benchmark.py --benchmark sopbench-bank-smoke-5
```

or your equivalent command.

Confirm from logs that tasks are no longer forcibly terminated at ~60s.

---

## Step 6: Launch the experiment
Run the benchmark enough times to compare against baseline.

Recommended minimum:
- 5 runs before change if not already available
- 5 runs after change

Preferred:
- 10+ runs after change if the benchmark is noisy

---

## Step 7: Document results and decision
At experiment end, compare:
- pass rate delta
- timeout failure count delta
- average runtime
- p95 runtime
- worst-case runtime

Rollback if:
- pass rate improves by less than 5 percentage points
- wall-clock cost is too high
- failures are not timeout-related

---

## 4. How to verify the change was applied correctly

## A. Static verification
Inspect the diff:

```bash
git diff -- path/to/config
```

Expected diff should show only this value change:

```diff
- per_task_timeout_seconds: 60
+ per_task_timeout_seconds: 120
```

or equivalent in JSON/Python.

---

## B. Runtime config verification
Print resolved benchmark config before execution.

Expected:

```text
benchmark: sopbench-bank-smoke-5
per_task_timeout_seconds: 120
```

If it still shows `60`, there is likely:
- another override file
- CLI override
- environment variable override
- cached compiled config

---

## C. Behavioral verification
Run a task known to fail near the old timeout threshold.

Expected behavior:
- task is allowed to run past 60s
- timeout, if it occurs, should happen near 120s instead of 60s

Look for logs like:

Before:
```text
Task timed out after 60.0 seconds
```

After:
```text
Task timed out after 120.0 seconds
```

or absence of timeout if the task finishes in 60–120s.

---

## D. Negative verification: confirm no unrelated changes
Verify these remain identical to baseline:
- prompt files checksum
- model identifier
- tool config
- retry policy
- task definitions

Useful commands:

```bash
git diff
```

and ensure only the intended config file/line changed.

---

## 5. What to monitor during the experiment

## Primary success metrics
### 1. Pass rate
Track:
- overall suite pass rate
- per-task pass rate

Success threshold per hypothesis:
- improvement of at least **5 percentage points**
- expected possible gain: **10–25 percentage points**

---

### 2. Timeout-related failure count
Track how many failures are explicitly due to timeout.

Examples:
- `timeout`
- `deadline exceeded`
- `task killed after max runtime`
- `validation exceeded per-task limit`

This is the most important causal metric.

---

## Secondary metrics
### 3. Task duration distribution
Collect:
- mean runtime per task
- median runtime
- p90/p95 runtime
- max runtime

Pay particular attention to tasks finishing in:
- `<60s`
- `60–120s`
- `>120s`

If many successful tasks move into the `60–120s` bucket, the timeout increase is doing useful work.

---

### 4. Benchmark wall-clock time
Monitor:
- total suite duration
- average run duration
- worst-case run duration

Expected downside:
- up to ~2x wall-clock in worst-case failure scenarios

---

### 5. Failure mode mix
Compare before vs after:
- timeout failures
- tool/MCP initialization failures
- handshake failures
- model errors
- assertion/scoring failures

Interpretation:
- If timeout failures decrease but are replaced by handshake/tool errors, root cause may be initialization instability rather than strict timeout.
- If timeout failures decrease and passes rise, hypothesis is supported.

---

### 6. Resource consumption
If available, track:
- runner CPU/memory
- MCP server startup time
- tool connection latency
- queue wait time
- concurrent benchmark slot occupancy

Longer timeouts can reduce throughput and increase resource contention.

---

## Recommended experiment logging table

Capture results per run in a CSV or spreadsheet like:

```text
timestamp, benchmark, commit, timeout_s, run_id, tasks_total, tasks_passed, tasks_failed, timeout_failures, avg_task_runtime_s, p95_task_runtime_s, total_wall_clock_s, notes
```

Example:

```text
2025-02-14T10:00:00Z,sopbench-bank-smoke-5,abc123,120,run_001,5,4,1,1,48,117,310,"task_3 exceeded timeout"
```

---

## Suggested commands for experiment execution

## Baseline confirmation
If baseline data is needed:

```bash
git checkout <baseline_commit_or_branch>
python scripts/run_benchmark.py --benchmark sopbench-bank-smoke-5
```

Repeat multiple times and store outputs.

## Apply experiment change
Edit config, commit to experiment branch:

```bash
git checkout -b exp/smoke-timeout-120s
git add path/to/config
git commit -m "Increase sopbench-bank-smoke-5 per-task timeout to 120s"
```

## Execute experiment runs
```bash
for i in {1..10}; do
  python scripts/run_benchmark.py --benchmark sopbench-bank-smoke-5 | tee logs/smoke_timeout120_run_${i}.log
done
```

---

## Rollback plan

If success criteria are not met, revert the single value:

### Git revert
```bash
git revert <commit_sha>
```

or edit directly:

```diff
- per_task_timeout_seconds: 120
+ per_task_timeout_seconds: 60
```

Rollback triggers:
- pass rate improvement < 5 percentage points
- unacceptable wall-clock increase
- no reduction in timeout-related failures

---

## Final expected minimal diff

Most likely the final change should be exactly this:

```diff
- per_task_timeout_seconds: 60
+ per_task_timeout_seconds: 120
```

for the benchmark config corresponding to `sopbench-bank-smoke-5`, with no other modifications.

If you want, I can also provide this as a PR-ready checklist or a runbook template.

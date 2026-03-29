# tg-smoke Design

## Hypothesis
Raise the task execution timeout for the 5-task smoke benchmark so that transient startup or tool-latency delays do not cause avoidable failures in MCP v2 end-to-end validation.

## Approach
Below is a concrete implementation plan to test the hypothesis:

# Goal
Increase the **per-task timeout** for the **`sopbench-bank-smoke-5`** benchmark to **120 seconds**, without changing prompts, model, retries, or execution logic.

---

# 1. Specific files to modify

Because the exact repo structure is not provided, implement this change in the benchmark definition/config layer only, not in shared runner defaults unless the smoke benchmark currently inherits timeout exclusively from a central default.

Modify the file(s) that define the `sopbench-bank-smoke-5` benchmark configuration. In most repos this is typically one of:

## Primary target
- `benchmarks/sopbench-bank-smoke-5.yaml`
- `benchmarks/sopbench-bank-smoke-5.json`
- `configs/benchmarks/sopbench-bank-smoke-5.yaml`
- `configs/benchmarks/sopbench-bank-smoke-5.json`
- `benchmarks/suites/sopbench-bank-smoke-5.yaml`

## If benchmark configs are code-defined
- `benchmarks/sopbench_bank_smoke_5.py`
- `src/benchmarks/sopbench_bank_smoke_5.ts`
- `src/benchmarks/registry.py`
- `src/benchmarks/registry.ts`

## Possible secondary files
Only if needed for visibility/documentation:
- `README.md` or `docs/benchmarks.md` — note timeout override for this benchmark
- `configs/defaults.yaml` or equivalent — only inspect, do not modify unless the smoke benchmark cannot be overridden locally

## Strong constraint
Do **not** modify:
- prompts
- model selection
- retry policy
- task code paths
- global timeout defaults for unrelated benchmarks

---

# 2. Exact changes to make

Implement a benchmark-local override so the timeout is explicitly set to `120` seconds.

## Case A: YAML benchmark config
If the benchmark file looks like YAML, add or update the timeout field:

```yaml
name: sopbench-bank-smoke-5
suite: sopbench-bank
task_count: 5

runner:
  per_task_timeout_seconds: 120
```

If the file already has a runner block:

```yaml
runner:
  per_task_timeout_seconds: 120
```

If the repo uses a flatter schema:

```yaml
timeout_seconds: 120
```

or:

```yaml
per_task_timeout: 120
```

Use the schema already used elsewhere in the repo. Do not invent a new field name unless no timeout field exists and the runner expects a specific one.

---

## Case B: JSON benchmark config

```json
{
  "name": "sopbench-bank-smoke-5",
  "suite": "sopbench-bank",
  "task_count": 5,
  "runner": {
    "per_task_timeout_seconds": 120
  }
}
```

Or if timeout is top-level in the existing schema:

```json
{
  "name": "sopbench-bank-smoke-5",
  "timeout_seconds": 120
}
```

---

## Case C: Python benchmark registry
If benchmark definitions are Python objects, update only this benchmark entry.

Example:

```python
SOPBENCH_BANK_SMOKE_5 = BenchmarkConfig(
    name="sopbench-bank-smoke-5",
    suite="sopbench-bank",
    task_count=5,
    per_task_timeout_seconds=120,
)
```

If defined in a registry list/dict:

```python
"sopbench-bank-smoke-5": BenchmarkConfig(
    name="sopbench-bank-smoke-5",
    per_task_timeout_seconds=120,
)
```

---

## Case D: TypeScript benchmark registry

```ts
export const sopbenchBankSmoke5: BenchmarkConfig = {
  name: "sopbench-bank-smoke-5",
  suite: "sopbench-bank",
  taskCount: 5,
  perTaskTimeoutSeconds: 120,
};
```

---

## If timeout is inherited from defaults
If the current benchmark inherits from a shared default, override it only for this benchmark.

Example YAML override:

```yaml
inherits: sopbench-bank-default
name: sopbench-bank-smoke-5

runner:
  per_task_timeout_seconds: 120
```

Example Python override:

```python
SMOKE_5 = dataclasses.replace(
    SOPBENCH_BANK_DEFAULT,
    name="sopbench-bank-smoke-5",
    task_count=5,
    per_task_timeout_seconds=120,
)
```

---

## Optional logging improvement
If the runner already logs benchmark config, no change needed. If not, add a single startup log line so verification is easy.

Example Python:

```python
logger.info(
    "Starting benchmark %s with per-task timeout=%ss",
    benchmark_config.name,
    benchmark_config.per_task_timeout_seconds,
)
```

Example TypeScript:

```ts
logger.info(
  `Starting benchmark ${config.name} with per-task timeout=${config.perTaskTimeoutSeconds}s`
);
```

Only add this if logging currently does not surface the effective timeout.

---

# 3. Order of operations

## Step 1: Locate the active benchmark definition
Find where `sopbench-bank-smoke-5` is defined.

Use one of:
```bash
rg "sopbench-bank-smoke-5" .
```

Also search for timeout schema names:
```bash
rg "per_task_timeout|timeout_seconds|perTaskTimeout|task timeout" .
```

Goal:
- identify the exact benchmark config file or code definition
- determine the existing timeout field name
- confirm whether the benchmark inherits defaults

---

## Step 2: Inspect current timeout behavior
Before changing anything, determine the current timeout value and whether it is benchmark-local or global.

Check:
- default runner timeout
- benchmark-specific overrides
- CLI/env overrides that may supersede config

Search:
```bash
rg "DEFAULT_TIMEOUT|timeout.*default|per_task_timeout|TASK_TIMEOUT" .
```

Document the prior value. This is necessary for rollback.

---

## Step 3: Apply benchmark-local timeout override
Set only `sopbench-bank-smoke-5` to **120 seconds**.

Do not change:
- retry count
- max attempts
- prompt text
- model
- task selection
- global defaults

---

## Step 4: Validate config syntax
Run the repo’s config validation / typecheck / lint.

Examples:
```bash
python -m py_compile $(git ls-files "*.py")
pytest -q tests/config
```

or:

```bash
npm run lint
npm run typecheck
npm test
```

or for YAML/JSON:
```bash
yamllint benchmarks/ configs/
jq . configs/benchmarks/sopbench-bank-smoke-5.json > /dev/null
```

---

## Step 5: Run a dry inspection of effective config
Use any existing command that prints benchmark config.

Examples:
```bash
python -m bench.runner show-config --benchmark sopbench-bank-smoke-5
```

or:
```bash
npm run benchmark -- --benchmark sopbench-bank-smoke-5 --print-config
```

Confirm the effective timeout is 120 seconds.

If no such command exists, run a single benchmark invocation with debug logging and inspect startup logs.

---

## Step 6: Execute baseline comparison runs
Run the unchanged baseline first if not already available from recent runs.

Minimum recommendation:
- 10 runs baseline with old timeout
- 10 runs experiment with new timeout

If runtime/cost is constrained:
- minimum 5 baseline runs and 5 experiment runs

Record for each run:
- pass/fail by task
- failure reason
- number of timeout failures
- total suite runtime
- per-task runtime distribution

---

## Step 7: Run experimental variant
Run the benchmark with the 120-second timeout applied.

Keep everything else fixed:
- same model
- same code version except this config change
- same environment
- same MCP version
- same retry behavior
- same task set

---

## Step 8: Compare results to success criteria
Evaluate against hypothesis and rollback criteria:

Success threshold:
- pass rate improves by at least 5 percentage points

Rollback threshold:
- pass rate improvement < 5 percentage points
- or runtime increases > 25% without pass-rate gain

---

# 4. How to verify the change was applied correctly

Use all of the following.

## A. Diff check
Verify the only functional change is benchmark timeout for `sopbench-bank-smoke-5`.

```bash
git diff --stat
git diff
```

Expected:
- only benchmark config definition changed
- optional logging/doc update only

---

## B. Effective config inspection
Confirm the runner resolves timeout to 120 seconds for this benchmark.

Examples:
```bash
python -m bench.runner show-config --benchmark sopbench-bank-smoke-5
```

Expected output should include something like:
```text
benchmark: sopbench-bank-smoke-5
per_task_timeout_seconds: 120
```

---

## C. Runtime log verification
At benchmark start, logs should show the timeout value.

Expected log:
```text
Starting benchmark sopbench-bank-smoke-5 with per-task timeout=120s
```

If no such log exists, inspect debug output or structured run metadata.

---

## D. Metadata artifact verification
If runs emit result JSON, verify timeout recorded in run metadata.

Example expected field:
```json
{
  "benchmark": "sopbench-bank-smoke-5",
  "config": {
    "per_task_timeout_seconds": 120
  }
}
```

Possible artifact locations:
- `artifacts/.../run.json`
- `results/.../metadata.json`
- `outputs/.../summary.json`

---

## E. Behavioral verification
Run one intentionally slow or known borderline task from the smoke benchmark and confirm:
- it is not forcibly terminated at the previous timeout boundary
- it can continue up to 120 seconds before timeout

If no deterministic slow task exists, inspect task duration logs from normal runs:
- tasks previously failing near old timeout threshold should now run longer before failing or pass successfully

---

# 5. What to monitor during the experiment

Monitor both outcome metrics and safety metrics.

## Primary metric
### Task completion / pass rate
Track:
- overall benchmark pass rate
- per-task pass rate across the 5 smoke tasks

Target:
- improvement of at least **5 percentage points**

---

## Secondary metric
### Timeout-specific failure count
Track:
- number of failures explicitly labeled timeout
- number of tasks terminated at timeout threshold
- proportion of all failures caused by timeout

This is the most direct signal for the hypothesis.

Expected if hypothesis is true:
- timeout failures decrease materially
- some prior timeout failures convert to passes

---

## Runtime metrics
### Per-task runtime
Track:
- mean runtime
- median runtime
- p95 runtime
- max runtime

### End-to-end benchmark wall-clock time
Track:
- average suite runtime
- worst-case suite runtime

Guardrail:
- runtime should not increase by more than **25%** unless pass rate clearly improves

---

## Failure mode mix
Track whether failures shift from:
- timeout
to:
- tool errors
- startup failures
- malformed outputs
- correctness failures

If timeout failures disappear but are replaced by other non-timeout failures, the timeout increase may not be the real fix.

---

## Correctness quality
Even though correctness is expected to remain stable, still monitor:
- task scoring outcomes
- output validity
- any increase in incomplete but non-timeout task finishes

Reason:
- longer runtime can expose additional downstream failure modes

---

## Resource / operational metrics
Track:
- CPU and memory usage if available
- MCP tool latency
- external dependency latency
- queue/wait time before tool execution

This helps validate whether startup/tool latency is causing timeout pressure.

---

## Variance across runs
Because smoke tests can be noisy, track:
- run-to-run variability in pass rate
- consistency of timeout reduction
- whether gains are concentrated in 1-2 tasks or spread across all 5

---

# Recommended experiment procedure

## Baseline
Run current main branch/config without timeout change:

```bash
for i in {1..10}; do
  ./run_benchmark.sh sopbench-bank-smoke-5 | tee logs/baseline-$i.log
done
```

## Treatment
Run branch with timeout=120:

```bash
for i in {1..10}; do
  ./run_benchmark.sh sopbench-bank-smoke-5 | tee logs/timeout120-$i.log
done
```

Replace `./run_benchmark.sh ...` with the repo’s actual runner command.

---

# Expected acceptance criteria

Adopt the change if:
- pass rate improves by **>= 5 percentage points**
- and runtime increase is acceptable, ideally **<= 25%** or justified by clear pass-rate gain
- and no correctness regression is observed

Rollback if:
- pass rate gain is **< 5 percentage points**
- or runtime increases **> 25%** without meaningful improvement
- or new operational issues appear

---

# Minimal example patch

## YAML example
```yaml
# configs/benchmarks/sopbench-bank-smoke-5.yaml
name: sopbench-bank-smoke-5
suite: sopbench-bank
task_count: 5

runner:
  per_task_timeout_seconds: 120
```

## Python example
```python
# src/benchmarks/registry.py
BENCHMARKS["sopbench-bank-smoke-5"] = BenchmarkConfig(
    name="sopbench-bank-smoke-5",
    suite="sopbench-bank",
    task_count=5,
    per_task_timeout_seconds=120,
)
```

---

# Final implementation checklist

- [ ] Locate benchmark definition for `sopbench-bank-smoke-5`
- [ ] Identify current timeout field/schema
- [ ] Record previous timeout value
- [ ] Set benchmark-local timeout to `120`
- [ ] Confirm no prompt/model/retry/code-path changes
- [ ] Run lint/typecheck/config validation
- [ ] Verify effective config shows `120`
- [ ] Run baseline and treatment comparison
- [ ] Monitor pass rate, timeout failures, runtime, correctness
- [ ] Roll back if improvement criteria are not met

If you want, I can also turn this into a PR-ready change list with exact `git diff` examples for YAML, Python, or TypeScript depending on your repo structure.

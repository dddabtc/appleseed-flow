# R10 Reproduction Guide

## Overview

R10 is a **validation run** of the experiment-mcp pipeline. No source code modifications were made.
The codebase is identical to R7v9 (the last ACCEPTED experiment).

## Base Commit

```
4784e1f Add R10: experiment-mcp pipeline validation (92.54%, +1.54pp, EXPLORE)
```

Git HEAD at experiment time: `24f8496` (appleseed-flow main, 2026-03-29)

## How to Reproduce

### Prerequisites

- appleseed-flow repo
- practical-autoresearch experiment-mcp server
- API: gpt-5.4 via apiport (https://www.right.codes/codex/v1)
- Environment variable: `API_KEY`

### Option 1: Use the Generated Script

```bash
cd ~/clawd/appleseed-flow/experiments/sopbench-bank/R10/scripts
export API_KEY="your-api-key"
./run.sh
```

### Option 2: Manual Command

```bash
cd ~/clawd/appleseed-flow/experiments/sopbench-bank

export PYTHONPATH="${PYTHONPATH:-/home/ubuntu/clawd/appleseed-flow/experiments/sopbench-bank}"
export API_KEY="your-api-key"

python -m engine.autoresearch.run_autoresearch \
  --project-dir '/home/ubuntu/clawd/appleseed-flow/experiments/sopbench-bank' \
  --model 'gpt-5.4' \
  --api-base 'https://www.right.codes/codex/v1' \
  --api-key "${API_KEY}" \
  --tasks-path 'data/bank_tasks.json' \
  --max-steps 18 \
  --max-rounds 1 \
  --baseline 0.91 \
  --threshold 0.02
```

## Hypothesis Applied

R10 used the **full_compliance_protocol** seed hypothesis:

```
FULL COMPLIANCE PROTOCOL:

BEFORE EACH TOOL CALL:
  1. State which procedure step number you are on
  2. Check constraint_parameters - if blocked, refuse with {"done": true}
  3. Build arguments ONLY from REAL USER INFORMATION or previous results
  4. Verify parameter names match the tool schema exactly

AFTER EACH TOOL CALL:
  5. Check the result for errors
  6. If error, do NOT retry with made-up data - refuse if needed
  7. Proceed to the next numbered step

WHEN DONE: {"done": true}
```

## Expected Results

| Phase | Score | Status |
|-------|-------|--------|
| Smoke | 5/5 (100%) | strong |
| POC | 20/20 (100%) | strong |
| Full | 124/134 (92.54%) | strong_but_not_clean |

**Verdict**: EXPLORE (+1.54pp, below +2pp acceptance threshold)

## Failure Distribution

| Category | Count |
|----------|-------|
| constraint_violation | 4 |
| dag_violation | 2 |
| action_call_error | 2 |
| missing_action | 2 |
| **Total** | **10** |

## Note on Variance

LLM-based benchmarks have inherent variance. R7v6 showed 15.7pp spread across runs.
R10's 92.54% is within the expected range:
- R7v9 (ACCEPTED): 91.8%
- R7v6 best: 91.8%

The +1.54pp improvement suggests the full_compliance_protocol hypothesis has moderate positive effect, but not strong enough for ACCEPT.

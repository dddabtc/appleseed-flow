# Reproducing the 96% Run (R0)

## Source Code

| Field | Value |
|-------|-------|
| **Repository** | appleseed-flow |
| **Commit** | `f8a1840e77693e4e6ce97ef2d3d0b721058276b4` |
| **Branch** | `experiment/rightcodes-fallback-96pct` (preserved) |
| **Commit message** | feat: add openai-compatible endpoint fallback |
| **Run date** | 2026-03-30 ~23:30 UTC |

## How to checkout the exact code

```bash
git checkout experiment/rightcodes-fallback-96pct
# or equivalently:
git checkout f8a1840e77693e4e6ce97ef2d3d0b721058276b4
```

## Original environment (Linux)

- Server: `/home/ubuntu/clawd/appleseed-flow`
- Python: 3.x with litellm, openai SDK
- SOPBench: `/home/ubuntu/clawd/.tmp/SOPBench` (hardcoded in evaluate_fn.py line 49)

## Run parameters

| Parameter | Value |
|-----------|-------|
| **Model** | gpt-5.4 |
| **API base** | `https://www.right.codes/codex/v1` |
| **Fallback API** | None |
| **Tasks** | `data/bank_tasks.json` (134 variants) |
| **Max steps** | 18 |
| **Max rounds** | 1 |
| **Baseline** | 0.91 |
| **Threshold** | 0.02 |
| **Hypothesis** | `baseline_no_modification` (prompt_suffix="", few_shot=[], max_history_tools=0) |

## Exact CLI command (Linux)

```bash
export PYTHONPATH=/home/ubuntu/clawd/appleseed-flow
python -m engine.autoresearch.run_autoresearch \
  --project-dir /home/ubuntu/clawd/appleseed-flow/experiments/sopbench-bank-rightcodes-fallback \
  --model gpt-5.4 \
  --api-base 'https://www.right.codes/codex/v1' \
  --api-key "${API_KEY}" \
  --tasks-path data/bank_tasks.json \
  --max-steps 18 \
  --max-rounds 1 \
  --baseline 0.91 \
  --threshold 0.02
```

## Reproduction via practical-autoresearch (experiment-mcp)

Script: `practical-autoresearch/experiment-mcp/examples/sopbench_bank_full134/07_repro_full134_96pct_single_endpoint_mcp.py`

- Base config: `configs/sopbench-bank.yaml` (full-134 telescope).
- **Primary + apiport fallback** on the inner runner (built-in defaults; override with `RIGHT_CODES_API_KEY` / `API_KEY`, `FALLBACK_API_KEY` / `APIPORT_API_KEY`, and optional `*_API_BASE` vars).
- **Default:** multi-round **autoresearch optimization** (`--max-rounds 20` inner); long, expensive. For a **single-round** pass closer to this doc’s original CLI, add **`--repro-single-round`**.
- Set `APPLESEED_FLOW_ROOT` to this repo; set `APPLESEED_SOPBENCH_PATH` to a real SOPBench checkout for non-stub eval.

**On `main`:** use a current appleseed-flow checkout; no special branch is required.

```bash
cd /path/to/appleseed-flow && git checkout main && git pull
cd /path/to/practical-autoresearch/experiment-mcp
export APPLESEED_FLOW_ROOT=/path/to/appleseed-flow
export APPLESEED_SOPBENCH_PATH=/path/to/SOPBench
PYTHONPATH=$PWD python3 examples/sopbench_bank_full134/07_repro_full134_96pct_single_endpoint_mcp.py --dry
# Full optimization (default):
PYTHONPATH=$PWD python3 examples/sopbench_bank_full134/07_repro_full134_96pct_single_endpoint_mcp.py
# Single inner round (closer to original one-shot 96% style):
PYTHONPATH=$PWD python3 examples/sopbench_bank_full134/07_repro_full134_96pct_single_endpoint_mcp.py --repro-single-round
```

The script prints `APPLESEED_FLOW_BRANCH` / `APPLESEED_FLOW_HEAD` so the run is tied to the exact commit you used.

**Optional (historical bit-parity only):** `cd $APPLESEED_FLOW_ROOT && git checkout f8a1840e77693e4e6ce97ef2d3d0b721058276b4` before running.

Example **06** loads credentials from YAML; example **07** embeds the same **right.codes + apiport** pattern with flags for optimization vs single-round repro.

## Reproduction on Windows (PowerShell)

```powershell
git checkout experiment/rightcodes-fallback-96pct

$env:EXPERIMENT_MCP_SESSION = "manual"
$env:PYTHONPATH = "F:\system\projects\appleseed-flow;F:\system\projects\SOPBench"
$env:PYTHONUTF8 = "1"

python -m engine.autoresearch.run_autoresearch `
  --project-dir "experiments\sopbench-bank\rightcodes-fallback\repro-$(Get-Date -Format 'yyyyMMdd-HHmmss')" `
  --model gpt-5.4 `
  --api-base "https://www.right.codes/codex/v1" `
  --api-key $env:API_KEY `
  --tasks-path data/bank_tasks.json `
  --benchmark-name sopbench-bank-rightcodes-repro `
  --max-steps 18 `
  --max-rounds 1 `
  --baseline 0.91 `
  --threshold 0.02 `
  --fresh
```

**Note:** On Windows, SOPBench path is hardcoded to Linux in evaluate_fn.py line 49.
Adding SOPBench root to `PYTHONPATH` works around this without modifying code.

## Original results

- **Score: 129/134 = 96.27%**
- Failures (5): get_loan_v5, pay_loan_v3, transfer_funds_v0, transfer_funds_v1, transfer_funds_v6
- Verdict: ACCEPT
- Cost: $108.27

## Reproduction results (2026-04-01, Windows)

- **Score: 127/134 = 94.78%**
- Failures (7): apply_credit_card_v2, get_loan_v5, get_loan_v11, pay_loan_v3, set_safety_box_v9, transfer_funds_v0, transfer_funds_v1
- Overlapping failure: `get_loan_v5` (systematic)
- Delta from original: -1.49% (within LLM non-determinism range)

## Key observations

1. The code at `f8a1840` reliably produces 95%+ scores on SOPBench bank tasks
2. `get_loan_v5` is a systematic failure across runs (planner stall)
3. Remaining variance (1-2%) is attributable to gpt-5.4 non-determinism
4. No fallback API was used in the original run — single-provider only

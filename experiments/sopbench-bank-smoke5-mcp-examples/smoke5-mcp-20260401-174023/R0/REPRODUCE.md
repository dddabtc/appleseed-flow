# Reproduce smoke5-mcp-20260401-174023

This document contains everything needed to reproduce this experiment result.

## Environment

- **Base commit:** `e839d05712f2f78406397ccc261fee26fe94292d`
- **Model:** gpt-5.4
- **API endpoint:** https://apiport.cc.cd/v1
- **Config file:** F:\system\projects\practical-autoresearch\experiment-mcp\configs\sopbench-bank-smoke-5.yaml

## Quick Start

```bash
# 1. Checkout base commit
git checkout e839d05712f2f78406397ccc261fee26fe94292d

# 2. Export API key
export OPENAI_API_KEY="<your_api_key>"

# 3. Run the experiment
cd F:\system\projects\appleseed-flow
"E:\Users\zhaod\anaconda3\python.exe" -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://apiport.cc.cd/v1 --api-key "${OPENAI_API_KEY}" --tasks-path F:/system/projects/appleseed-flow/data/bank_tasks.json --task-ids close_account_v0,apply_credit_card_v0,cancel_credit_card_v0,deposit_funds_v0,transfer_funds_v0 --benchmark-name sopbench-bank-smoke5-20260401-174023 --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir F:/system/projects/appleseed-flow/experiments/sopbench-bank-smoke5-run-20260401-174023 --fresh
```

## Config Artifact

See `code/config_artifact.yaml` for deployable configuration.

## Expected Results

### Telescope Phases

- **Smoke:** 0.2000

### Final Score

- **Score:** 0.2000
- **Baseline:** 0.9100
- **Delta:** -0.7100
- **Verdict:** REJECT

## Variance Note

This is an LLM-based experiment. Expect ±5-10% score variation across runs
due to model stochasticity. The recorded score represents a single run.

## Hypothesis

Five-task smoke pass to validate MCP orchestration + appleseed-flow runner wiring.

## Approach

Run experiment-mcp ``run_full_experiment`` with sopbench-bank-smoke-5 config: smoke/POC/full sizes are all 5 and runner_command already pins five task IDs; fresh inner/outer dirs per timestamp.

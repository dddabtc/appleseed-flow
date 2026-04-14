# Reproduce local-mcp-check-20260401-141057

This document contains everything needed to reproduce this experiment result.

## Environment

- **Base commit:** `b11d1a45d94af6ba729358fa4334a5d6ce04b462`
- **Model:** gpt-5.4
- **API endpoint:** https://apiport.cc.cd/v1
- **Config file:** F:\system\projects\practical-autoresearch\experiment-mcp\configs\sopbench-bank-smoke-one.yaml

## Quick Start

```bash
# 1. Checkout base commit
git checkout b11d1a45d94af6ba729358fa4334a5d6ce04b462

# 2. Export API key
export OPENAI_API_KEY="<your_api_key>"

# 3. Run the experiment
cd F:\system\projects\appleseed-flow
"E:\Users\zhaod\anaconda3\python.exe" -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://apiport.cc.cd/v1 --api-key "${OPENAI_API_KEY}" --tasks-path data/bank_tasks.json --task-ids close_account_v0 --benchmark-name sopbench-bank-smoke-one --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir F:/system/projects/appleseed-flow --fresh
```

## Config Artifact

See `code/config_artifact.yaml` for deployable configuration.

## Expected Results

### Telescope Phases

- **Smoke:** 1.0000
- **POC:** 1.0000
- **Full:** 1.0000

### Final Score

- **Score:** 1.0000
- **Baseline:** 0.9100
- **Delta:** +0.0900
- **Verdict:** PENDING_REVIEW

## Variance Note

This is an LLM-based experiment. Expect ±5-10% score variation across runs
due to model stochasticity. The recorded score represents a single run.

## Hypothesis

Local smoke: verify MCP + appleseed-flow subprocess on this machine.

## Approach

Single-task smoke config; minimal scope.

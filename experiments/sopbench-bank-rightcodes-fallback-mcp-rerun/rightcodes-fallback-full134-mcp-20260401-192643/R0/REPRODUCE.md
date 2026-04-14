# Reproduce rightcodes-fallback-full134-mcp-20260401-192643

This document contains everything needed to reproduce this experiment result.

## Environment

- **Base commit:** `a18c8d9f481c2036ee2b3ae7e8be5f6c13e8c167`
- **Model:** gpt-5.4
- **API endpoint:** https://right.codes/codex/v1
- **Config file:** F:\system\projects\practical-autoresearch\experiment-mcp\configs\sopbench-bank.yaml

## Quick Start

```bash
# 1. Checkout base commit
git checkout a18c8d9f481c2036ee2b3ae7e8be5f6c13e8c167

# 2. Export API keys
export OPENAI_API_KEY="<right_codes_api_key>"
export OPENAI_API_KEY_FALLBACK="<fallback_api_key>"

# 3. Run the experiment
cd F:\system\projects\appleseed-flow
"E:\Users\zhaod\anaconda3\python.exe" -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://right.codes/codex/v1 --api-key "${OPENAI_API_KEY}" --tasks-path data/bank_tasks.json --benchmark-name sopbench-bank-rightcodes-fallback-20260401-192643 --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir F:/system/projects/appleseed-flow/experiments/sopbench-bank-rightcodes-rerun-20260401-192643 --fresh --fallback-api-base https://apiport.cc.cd/v1 --fallback-api-key "${OPENAI_API_KEY_FALLBACK}"
```

## Config Artifact

See `code/config_artifact.yaml` for deployable configuration.

## Expected Results

### Telescope Phases

- **Smoke:** 1.0000
- **POC:** 0.9000
- **Full:** 0.8358

### Final Score

- **Score:** 0.8358
- **Baseline:** 0.9100
- **Delta:** -0.0742
- **Verdict:** REJECT

## Variance Note

This is an LLM-based experiment. Expect ±5-10% score variation across runs
due to model stochasticity. The recorded score represents a single run.

## Hypothesis

Baseline full-134 recheck using right.codes as primary OpenAI-compatible endpoint with apiport fallback, isolated under fresh inner/outer experiment directories.

## Approach

Run experiment-mcp ``run_full_experiment`` with sopbench-bank.yaml telescope and artifacts layout; inject runner + MCP ``llm`` credentials from sopbench-bank-full134-latestfailed10.yaml; fresh benchmark name and project-dir per timestamp.

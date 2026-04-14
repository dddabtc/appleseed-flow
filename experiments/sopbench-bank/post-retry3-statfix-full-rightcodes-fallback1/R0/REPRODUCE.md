# Reproduce post-retry3-statfix-full-rightcodes-fallback1

This document contains everything needed to reproduce this experiment result.

## Environment

- **Base commit:** `e8691701632c29d92d2033418a0acc223dc8ddde`
- **Model:** gpt-5.4
- **API endpoint:** https://right.codes/codex/v1
- **Config file:** /home/ubuntu/practical-autoresearch/experiment-mcp/configs/sopbench-bank.yaml

## Quick Start

```bash
# 1. Checkout base commit
git checkout e8691701632c29d92d2033418a0acc223dc8ddde

# 3. Run the experiment
cd /home/ubuntu/clawd/appleseed-flow-main
PYTHONPATH=/home/ubuntu/clawd/appleseed-flow-main python3 -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://right.codes/codex/v1 --api-key sk-5a01fc31c79e437c848992bf76951ad0 --fallback-api-base https://apiport.cc.cd/v1 --fallback-api-key sk-cb8f69dedbedcc77c3d1bfe44e45c0991294937d4baf6dbd9ebd4050d04cf5de --tasks-path data/bank_tasks.json --benchmark-name sopbench-bank --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir /home/ubuntu/clawd/appleseed-flow-main/experiments/sopbench-bank --phase full --fresh
```

## Config Artifact

See `code/config_artifact.yaml` for deployable configuration.

## Expected Results

### Telescope Phases

- **Smoke:** 1.0000
- **POC:** 0.9500
- **Full:** 0.9254

### Final Score

- **Score:** 0.9254
- **Baseline:** 0.9100
- **Delta:** +0.0154
- **Verdict:** EXPLORE

## Variance Note

This is an LLM-based experiment. Expect ±5-10% score variation across runs
due to model stochasticity. The recorded score represents a single run.

## Hypothesis

With request-level retries in experiment-mcp and the periodic-report phase-stat contamination fixed, a fresh full benchmark on right.codes with apiport fallback should provide cleaner monitoring and more robust LLM calls.

## Approach

Run a new full SOPBench bank benchmark using right.codes as primary and apiport as fallback, with request_max_retries=3 for experiment-mcp LLM calls and no auto-commit.

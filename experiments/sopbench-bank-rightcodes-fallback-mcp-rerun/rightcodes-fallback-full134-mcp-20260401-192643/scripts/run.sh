#!/usr/bin/env bash
set -euo pipefail
cd F:\system\projects\appleseed-flow
"E:\Users\zhaod\anaconda3\python.exe" -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://right.codes/codex/v1 --api-key "${OPENAI_API_KEY:?Set OPENAI_API_KEY env var}" --tasks-path data/bank_tasks.json --benchmark-name sopbench-bank-rightcodes-fallback-20260401-192643 --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir F:/system/projects/appleseed-flow/experiments/sopbench-bank-rightcodes-rerun-20260401-192643 --fresh --fallback-api-base https://apiport.cc.cd/v1 --fallback-api-key "${OPENAI_API_KEY_FALLBACK:?Set OPENAI_API_KEY_FALLBACK env var}"

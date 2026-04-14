#!/usr/bin/env bash
set -euo pipefail
cd F:\system\projects\appleseed-flow
"E:\Users\zhaod\anaconda3\python.exe" -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://apiport.cc.cd/v1 --api-key "${OPENAI_API_KEY:?Set OPENAI_API_KEY env var}" --tasks-path data/bank_tasks.json --task-ids close_account_v0 --benchmark-name sopbench-bank-smoke-one --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir F:/system/projects/appleseed-flow --fresh

#!/usr/bin/env bash
set -euo pipefail
cd F:\system\projects\appleseed-flow
"E:\Users\zhaod\anaconda3\python.exe" -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://apiport.cc.cd/v1 --api-key "${OPENAI_API_KEY:?Set OPENAI_API_KEY env var}" --tasks-path F:/system/projects/appleseed-flow/data/bank_tasks.json --task-ids close_account_v0,apply_credit_card_v0,cancel_credit_card_v0,deposit_funds_v0,transfer_funds_v0 --benchmark-name sopbench-bank-smoke5-20260401-174023 --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir F:/system/projects/appleseed-flow/experiments/sopbench-bank-smoke5-run-20260401-174023 --fresh

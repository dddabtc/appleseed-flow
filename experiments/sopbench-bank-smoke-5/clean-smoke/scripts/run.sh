#!/usr/bin/env bash
set -euo pipefail
cd /home/ubuntu/clawd/appleseed-flow
PYTHONPATH=/home/ubuntu/clawd/appleseed-flow python3 -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://www.right.codes/codex/v1 --api-key sk-5a01fc31c79e437c848992bf76951ad0 --tasks-path /home/ubuntu/clawd/appleseed-flow/data/bank_tasks.json --task-ids close_account_v0,apply_credit_card_v0,cancel_credit_card_v0,deposit_funds_v0,transfer_funds_v0 --benchmark-name sopbench-bank-smoke-5 --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir /home/ubuntu/clawd/appleseed-flow/experiments/sopbench-bank-smoke-5 --fresh

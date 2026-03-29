#!/usr/bin/env bash
set -euo pipefail
cd /home/ubuntu/clawd/atlas-flow
PYTHONPATH=/home/ubuntu/clawd/atlas-flow python3 -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --tasks-path data/bank_tasks.json --task-ids close_account_v0 --benchmark-name sopbench-bank-smoke-one --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir /home/ubuntu/clawd/atlas-flow --fresh

#!/bin/bash
cd /home/ubuntu/clawd/appleseed-flow
PYTHONPATH=/home/ubuntu/clawd/appleseed-flow nohup python3 -m engine.autoresearch.run_autoresearch \
  --baseline 0.91 \
  --model gpt-5.4 \
  --api-base https://www.right.codes/codex/v1 \
  --api-key sk-5a01fc31c79e437c848992bf76951ad0 \
  --tasks-path data/bank_tasks.json \
  --benchmark-name sopbench-bank \
  --max-rounds 1 \
  --threshold 0.02 \
  --max-steps 18 \
  --project-dir /home/ubuntu/clawd/appleseed-flow \
  --fresh \
  > experiments/sopbench-bank/R7v8/logs/full-run.log 2>&1 &
echo "PID: $!"

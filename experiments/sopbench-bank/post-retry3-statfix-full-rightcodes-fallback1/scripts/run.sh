#!/usr/bin/env bash
set -euo pipefail
cd /home/ubuntu/clawd/appleseed-flow-main
PYTHONPATH=/home/ubuntu/clawd/appleseed-flow-main python3 -m engine.autoresearch.run_autoresearch --baseline 0.91 --model gpt-5.4 --api-base https://right.codes/codex/v1 --api-key sk-5a01fc31c79e437c848992bf76951ad0 --fallback-api-base https://apiport.cc.cd/v1 --fallback-api-key sk-cb8f69dedbedcc77c3d1bfe44e45c0991294937d4baf6dbd9ebd4050d04cf5de --tasks-path data/bank_tasks.json --benchmark-name sopbench-bank --max-rounds 1 --threshold 0.02 --max-steps 18 --project-dir /home/ubuntu/clawd/appleseed-flow-main/experiments/sopbench-bank --phase full --fresh

# R7v3 Current Status

## Code
- `engine/sopbench/compiler.py`: R7v3 constraint verbalization injected into system prompt.
- `engine/steps/agent_loop.py`: pre-execution target-action constraint audit added.
- `tests/test_sopbench_dag_engine.py`: added prompt-injection and deterministic constraint-block tests.

## Validation
- `pytest -q tests/test_sopbench_dag_engine.py engine/sopbench/test_agent_loop.py`
  - Result: **9 passed**
- Smoke 5: **5/5 passed**
- POC 20 (R6 incorrect_action_call subset): **20/20 passed**
- Full 134: **118/134 = 88.1%**

## Full 134 Outcome
- Result JSON: `experiments/sopbench-bank/R7v3/results/full134-r7v3.json`
- Log: `experiments/sopbench-bank/R7v3/logs/full134.log.gz`
- Failure breakdown:
  - `agent_did_not_complete`: 8
  - `incorrect_action_call`: 3
  - `dirgraph_violation`: 3
  - `constraint_violation`: 2

## Comparison
- vs R7v2: **118/134 vs 122/134** → **-3.0pp**
- vs R6: **118/134 vs 82/134** → **+26.9pp**
- vs native baseline: **88.1% vs 72.4%** → **+15.7pp**

## Status
- R7v3 is **completed**.
- R7v3 validates the production-mode architecture (constraint injection + post-LLM audit + retry), but the full 134 score did **not** beat R7v2.
- Current best honest round remains **R7v2 (122/134 = 91.0%)**.

## Conclusion
- Verdict: **ACCEPT**
- Reason: constraint injection makes the LLM over-cautious on some positive cases.
- Next step: investigate R7v3 regressions vs R7v2 and consider a hybrid approach.

## Artifacts
- Smoke JSON: `experiments/sopbench-bank/R7v3/results/smoke5-r7v3.json`
- POC JSON: `experiments/sopbench-bank/R7v3/results/poc20-r7v3.json`
- Full JSON: `experiments/sopbench-bank/R7v3/results/full134-r7v3.json`
- Logs: `experiments/sopbench-bank/R7v3/logs/`

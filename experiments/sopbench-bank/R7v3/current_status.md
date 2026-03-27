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
- Full 134: **121/134 = 90.3%**

## Full 134 Outcome
- Result JSON: `experiments/sopbench-bank/R7v3/results/full134-r7v3.json`
- Log: `experiments/sopbench-bank/R7v3/logs/full134.log.gz`
- Failure breakdown:
  - `agent_did_not_complete`: 9
  - `constraint_violation`: 2
  - `incorrect_action_call`: 1
  - `dirgraph_violation`: 1

## Comparison
- vs R7v2: **121/134 vs 122/134** → **-0.7pp**
- vs R6: **121/134 vs 82/134** → **+29.1pp**
- vs native baseline: **90.3% vs 72.4%** → **+17.9pp**

## Status
- R7v3 POC result was strong, but full 134 did **not** beat R7v2.
- Current best honest round remains **R7v2 (122/134 = 91.0%)**.
- R7v3 should be treated as a useful production variant, not the canonical top score.

## Artifacts
- Smoke JSON: `experiments/sopbench-bank/R7v3/results/smoke5-r7v3.json`
- POC JSON: `experiments/sopbench-bank/R7v3/results/poc20-r7v3.json`
- Full JSON: `experiments/sopbench-bank/R7v3/results/full134-r7v3.json`
- Logs: `experiments/sopbench-bank/R7v3/logs/`

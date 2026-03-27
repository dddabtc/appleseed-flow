# R7v3 Report

## Summary
R7v3 adds a two-layer defense for SOPBench bank tasks:
1. **Inject** hard constraints into the prompt before each LLM call.
2. **Audit** target-action calls after the LLM responds but before tool execution.

This preserves R7v2 early-done gating as a second line of defense.

## What changed

### Prompt-side constraint verbalization
`engine/sopbench/compiler.py`
- Verbalizes the constraint tree into an explicit `### Action Constraints` section.
- Prepends SOPBench native dependency text if available, then appends the explicit R7v3 section.
- Keeps compatibility with existing `compile_agent_loop()` flow generation.

### Runtime target-action audit
`engine/steps/agent_loop.py`
- Only audits when the chosen tool is the task target action.
- Evaluates current runtime state from `initial_state` + `tool_calls_made`.
- If constraints are deterministically false (`actual=False`), blocks execution and injects:
  - `Observation: Constraint violation — <type> failed (<details>). The target action cannot succeed. You should complete the task and report the failure.`
- Consumes a step, not a tool-call.
- Uses the same correction-injection pattern as DAG prerequisite blocking.

## Tests
- `pytest -q tests/test_sopbench_dag_engine.py engine/sopbench/test_agent_loop.py`
- Result: **9 passed**

## Smoke
- Script: `experiments/sopbench-bank/R7v3/scripts/run_smoke5.py`
- Result: **5/5 = 100%**
- Completion rate: **5/5 = 100%**

## POC (20 R6 failures)
- Script: `experiments/sopbench-bank/R7v3/scripts/run_poc20.py`
- Tasks file: `experiments/sopbench-bank/R6/results/r6_incorrect20_tasks.json`
- Result: **20/20 = 100%**
- Completion rate: **19/20 = 95%**

## Full 134
- Script: `experiments/sopbench-bank/R7v3/scripts/run_full134.py`
- Result JSON: `experiments/sopbench-bank/R7v3/results/full134-r7v3.json`
- Result: **118/134 = 88.1%**
- Delta vs R7v2: **-4/134 (-3.0pp)**
- Delta vs R6: **+36/134 (+26.9pp)**
- Delta vs native baseline: **+15.7pp**

### Failure breakdown
- `agent_did_not_complete`: 8
- `incorrect_action_call`: 3
- `dirgraph_violation`: 3
- `constraint_violation`: 2

### Failed tasks
- `cancel_credit_card_v3` — `agent_did_not_complete`
- `cancel_credit_card_v7` — `agent_did_not_complete`
- `get_loan_v0` — `agent_did_not_complete`
- `pay_bill_v0` — `agent_did_not_complete`
- `pay_bill_with_credit_card_v0` — `agent_did_not_complete`
- `pay_bill_with_credit_card_v2` — `constraint_violation`
- `pay_bill_with_credit_card_v3` — `constraint_violation`
- `pay_loan_v0` — `agent_did_not_complete`
- `pay_loan_v1` — `agent_did_not_complete`
- `pay_loan_v3` — `incorrect_action_call`
- `pay_loan_v4` — `incorrect_action_call`
- `set_safety_box_v0` — `agent_did_not_complete`
- `transfer_funds_v7` — `dirgraph_violation`
- `transfer_funds_v9` — `agent_did_not_complete`
- `transfer_funds_v10` — `incorrect_action_call`
- `transfer_funds_v15` — `dirgraph_violation`

## Verdict
R7v3 is **ACCEPTED** as a production-mode architecture variant. It validates the inject + audit + retry design, but it does **not** beat R7v2 on the canonical SOPBench full-134 benchmark.

## Why it regressed vs R7v2
Constraint injection appears to make the LLM more cautious on some positive cases. The system avoids invalid target actions more reliably, but in exchange it over-hesitates or fails to complete certain legitimate actions.

## Next step
Investigate the specific R7v3 regressions relative to R7v2 and evaluate a hybrid approach that keeps production-mode safety while recovering lost positive-case completions.

## Caveats
- The targeted audit-only follow-up run started after full134 finished; it does not change the canonical full134 score above.
- The prompt verbalization code currently contains both a generic tree verbalizer and a richer atom verbalizer path; functionally OK, but it could be simplified later.

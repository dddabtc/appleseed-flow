# Current Status

**Last updated:** 2026-03-28
**Current round:** R7v9 (SOPBench Bank)
**Status:** ✅ Complete — ACCEPTED (91.8%, +4.5% over baseline)

## What happened
- R7v7 baseline: 87.3% (117/134)
- R7v9 hypothesis: fix credit_cards dict/list format mismatch in evaluator
- R7v9 Smoke: 5/5 (100%)
- R7v9 POC: 20/20 (100%) — all cancel_credit_card variants now pass
- R7v9 FULL: 123/134 (91.8%) — ACCEPTED
- Delta: +6 tasks (+4.5%)
- Cost: ~$99.50

## Root cause fixed
`_fix_credit_cards_in_content` converted agent's `internal_get_database` response from dict→list format, but the evaluator's `Bank_Strict` returns dict format (initialized with dict via `_fix_credit_cards_format`). This mismatch caused `constraint_not_violated=False` for all cancel_credit_card variants that called `internal_get_database`.

## Key improvements
- cancel_credit_card: 12/17 → 17/17 (100%) — all 5 constraint_violation failures fixed
- apply_credit_card: 9/9 maintained

## Remaining 11 failures
- pay_bill_with_credit_card: 4 failures (constraint_violation — tool availability)
- get_loan: 3 failures (missing_action, dag_violation, agent_did_not_complete)
- transfer_funds: 1 failure (dirgraph_violation)
- open_account: 1 failure (invalid_tool_call)
- pay_loan: 1 failure (incorrect_action_call)
- set_safety_box: 1 failure (agent_did_not_complete)

## Artifacts
- `experiments/sopbench-bank/R7v9/report.md` — full experiment report
- `experiments/sopbench-bank/R7v9/design.md` — design doc
- `experiments/sopbench-bank/R7v9/thoughts.md` — hypothesis
- `experiments/sopbench-bank/R7v9/code/changes.patch` — code diff
- `experiments/sopbench-bank/R7v9/logs/full-run.log` — autoresearch log

## New baseline
91.8% (123/134) — R7v9

## Next step
- Investigate pay_bill_with_credit_card failures (4/5 failing — constraint_violation, tool availability issue)
- Investigate get_loan failures (3/12 failing — mixed failure modes)
- Investigate transfer_funds failures (3/23 failing — dirgraph_violation)

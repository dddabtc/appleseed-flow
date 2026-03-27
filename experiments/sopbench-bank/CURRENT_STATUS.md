# Current Status

- Updated: 2026-03-27T15:02:00-03:00
- State: R7v3 full 134 completed
- Goal: Improve SOPBench bank task completion via deterministic constraint enforcement
- Phase: R7 analysis complete

## Architecture Principle

Deterministic logic compiled and enforced by the system; LLM only used for irreducibly uncertain tasks.

Complete loop: inject constraints → call LLM → audit output → execute or reject+retry

## Results So Far

| Round | Score | vs Native Baseline (72.4%) | Key Change | Verdict |
|-------|-------|---------------------------|------------|---------|
| Native baseline | 97/134 = 72.4% | — | SOPBench official | ACCEPT |
| R0 | — | — | Hook framework + trace logging | ACCEPT |
| R1 | — | — | Target tool filter fix | ACCEPT |
| R2 | 119/134 = 88.8% | +16.4pp | Post-LLM hooks (empty args guard + should_succeed interception) | ACCEPT |
| R4 | 127/134 = 94.8% | +22.4pp | max_steps 15→18 | ACCEPT |
| R5 | 125/134 = 93.3% | +20.9pp | max_tool_calls=10 (SOPBench alignment) | ACCEPT |
| R6 | 82/134 = 61.2% | -11.2pp | Remove action_should_succeed cheat | ACCEPT (honest baseline) |
| R7v1 | 0/20 POC | — | Constraint gate at tool execution layer | REJECT |
| R7v2 | 122/134 = 91.0% | +18.6pp | Constraint gate at early-done layer | ACCEPT |
| R7v3 | 118/134 = 88.1% | +15.7pp | Production mode: inject + audit + retry | ACCEPT (production mode validated), but not best |

## R7v3 Summary

- Full result: **118/134 = 88.1%**
- Compared with R7v2: **-4 tasks / -3.0pp**
- Compared with R6: **+36 tasks / +26.9pp**
- Compared with native baseline: **+15.7pp**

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

## Conclusion

- **Canonical best honest round remains R7v2 (122/134 = 91.0%)**.
- R7v3 validates the production-mode architecture, but the extra audit/retry layer did not improve the overall full-bank score.
- Next work should investigate R7v3 regressions vs R7v2 and test a hybrid approach that keeps safety while recovering positive-case completions.

## Artifacts

- R7v3 report: `experiments/sopbench-bank/R7v3/report.md`
- R7v3 status: `experiments/sopbench-bank/R7v3/current_status.md`
- Full result JSON: `experiments/sopbench-bank/R7v3/results/full134-r7v3.json`
- Full log (compressed): `experiments/sopbench-bank/R7v3/logs/full134.log.gz`

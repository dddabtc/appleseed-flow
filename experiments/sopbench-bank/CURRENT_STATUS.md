# Current Status

- Updated: 2026-03-28T14:45:00-03:00
- State: R7v7 completed — parameter-aware path computation fix
- Goal: Improve SOPBench bank task completion via deterministic constraint enforcement
- Phase: R7v7 complete, analyzing remaining failures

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
| R7v4 | — | — | See R7v4/report.md | — |
| R7v5 | 119/134 = 88.8% | +16.4pp | Baseline for R7v6 | ACCEPT |
| R7v6 (R1) | 123/134 = 91.8% | +19.4pp | Harness fixes: DAG prereq + commit-to-finish | ADOPT (best single run) |
| R7v6 (Rerun) | 102/134 = 76.1% | +3.7pp | Same config, reproducibility test | High variance |
| R7v7 | 117/134 = 87.3% | +14.9pp | Parameter-aware path computation fix | ACCEPT (+2.2pp vs R7v6 mean) |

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

- **R7v6 multi-run mean: 85.1% (342/402 across 3 runs)**
- **R7v7: 87.3% (117/134) — +2.2pp vs R7v6 mean**
- Single-run best: 91.8% (R7v6 R1), but not reproducible
- Range: 76.1% — 91.8% (15.7pp spread) — R7v7 needs multi-run to verify variance reduction
- Root cause of path/prereq contradiction fixed in R7v7 (parameter-aware matching)
- Remaining failures: agent behavior problem — model doesn't follow stated prerequisite path on transfer_funds tasks
- Next: multi-run R7v7 to verify variance reduction; investigate prompt engineering for path-following

## Artifacts

- R7v3 report: `experiments/sopbench-bank/R7v3/report.md`
- R7v3 status: `experiments/sopbench-bank/R7v3/current_status.md`
- R7v7 report: `experiments/sopbench-bank/R7v7/report.md`
- R7v7 code diff: `experiments/sopbench-bank/R7v7/code/605b8a3.diff`
- R7v7 full run log: `experiments/sopbench-bank/R7v7/logs/full-run.log`
- R7v6 report: `experiments/sopbench-bank/R7v6/report.md`
- R7v6 autoresearch log: `experiments/sopbench-bank/autoresearch-r7v6-repro4.log`
- R7v6 autoresearch experiment dir: `experiments/sopbench-bank/R0_20260328T141929/`

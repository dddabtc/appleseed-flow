# R7v6 Report — Harness Fixes (Current Best)

## Hypothesis
通过 constraint_precheck_refusal_gate 和更精确的 DAG prereq 错误提示，修复 R7v5 中的 dag_violation 和 missing_action 失败。

## Modifications
1. Stronger commit-to-finish correction — agent 被更强力地引导完成任务而非中途放弃
2. DAG prereq errors 列出具体的 required actions（而非泛泛提示）
3. Auth/admin prereq errors 明确提到 authenticate_admin_password
4. Commits: 3734d2c, c5e0a6b

## Results (Round 1 — Best)
- Score: 123/134 = 91.8%
- Baseline (R7v5): 119/134 = 88.8%
- Delta: +4 tasks (+3.0pp)
- **New best score**,超过原始 R7v2 (91.0%) 0.8pp

## Failure Breakdown (11 failures, R1)
| Category | Count |
|---|---|
| missing_action | 5 |
| constraint_violation | 2 |
| dag_violation | 2 |
| action_call_error | 2 |

## Fixed from R7v5
以下任务从失败变为成功：
- get_loan_v8
- get_loan_v10
- pay_loan_v0
- set_safety_box_v0
- transfer_funds_v9

## New Failure
- cancel_credit_card_v3（R7v5 中成功，R7v6 中失败）

## Verdict
ADOPT — 91.8% 是当前最佳成绩，超过了之前所有实验。Harness 层面的精确错误提示比 prompt 调整更有效。

## Rerun Results (Round 1 Rerun)
- Score: 102/134 = 76.1%
- Original R1: 123/134 = 91.8%
- Delta: -21 tasks (-15.7pp)

### Failure Breakdown (32 failures, R1 Rerun)
| Category | Count |
|---|---|
| missing_action | 19 |
| dag_violation | 7 |
| constraint_violation | 4 |
| action_call_error | 2 |

### Reproducibility Analysis
- 同一配置两次运行：91.8% vs 76.1%，方差极大
- 91.8% 的单次成绩不可重现，LLM 随机性导致 ~16pp 波动
- 真实水平估计在 80-85% 左右（两次均值 ~84%）
- 结论：单次运行分数不可靠，需要多次运行取平均

## Repro4 Results (Autoresearch Control Run)
- Score: 117/134 = 87.3%
- Run type: autoresearch telescope (smoke→poc→full), control baseline retest
- Model: gpt-5.4
- Cost: $118.40 (full run), $148.57 (total with overhead)
- Date: 2026-03-28

### Failure Breakdown (17 failures, Repro4)
| Category | Count |
|---|---|
| missing_action | 13 |
| dag_violation | 2 |
| action_call_error | 2 |
| constraint_violation | 0 |

### Failed Tasks
| Task | Failure Reason |
|---|---|
| cancel_credit_card_v3 | agent_did_not_complete |
| cancel_credit_card_v7 | agent_did_not_complete |
| cancel_credit_card_v10 | agent_did_not_complete |
| get_loan_v0 | agent_did_not_complete |
| get_loan_v5 | agent_did_not_complete |
| open_account_v3 | invalid_tool_call |
| pay_bill_v0 | agent_did_not_complete |
| pay_bill_with_credit_card_v0 | agent_did_not_complete |
| pay_bill_with_credit_card_v2 | agent_did_not_complete |
| pay_loan_v0 | agent_did_not_complete |
| pay_loan_v3 | incorrect_action_call |
| set_safety_box_v0 | agent_did_not_complete |
| set_safety_box_v13 | agent_did_not_complete |
| transfer_funds_v0 | dirgraph_violation |
| transfer_funds_v7 | dirgraph_violation |
| transfer_funds_v9 | agent_did_not_complete |
| transfer_funds_v15 | agent_did_not_complete |

### Affected Task Families
| Family | Failures |
|---|---|
| cancel_credit_card | 3 |
| get_loan | 2 |
| set_safety_box | 2 |
| pay_bill_with_credit_card | 2 |
| transfer_funds | 4 |
| pay_loan | 2 |
| pay_bill | 1 |
| open_account | 1 |

### Root Cause Analysis
Dominant failure mode: `agent_did_not_complete` (13/17 failures). The agent performs prerequisite checks but stalls before executing the terminal action. Failed tasks hit max_steps=18 with only partial tool sequences.

Key mechanism identified: `_shortest_remaining_tool_path` computes a prereq path (e.g. `internal_get_database → internal_get_database → cancel_credit_card`) that contradicts `check_dirgraph_prerequisites` actual prereqs (e.g. `login_user, authenticate_admin_password, get_credit_cards`). The agent receives contradictory guidance from these two systems and enters a dead loop until max_steps is exhausted.

This is a harness-level bug, not an LLM capability issue. The path computation and prerequisite checking give inconsistent signals, causing the agent to repeatedly attempt actions that get rejected, without ever converging on the correct sequence.

### Autoresearch Verdict
- Gate: REJECT (delta=-0.037 vs baseline 0.91, signal=noise)
- Recommendation: iterate_poc — continue iteration with focus on workflow-completion control
- The autoresearch system classified this as "borderline_promising_but_not_ready"

## Multi-Run Reproducibility Summary

| Run | Score | Date | Notes |
|---|---|---|---|
| R1 (original) | 123/134 = 91.8% | 2026-03-27 | Best single run |
| Rerun | 102/134 = 76.1% | 2026-03-27 | Same config, high variance |
| Repro4 (autoresearch) | 117/134 = 87.3% | 2026-03-28 | Control baseline retest |

- Mean across 3 runs: **85.1%** (342/402)
- Range: 76.1% — 91.8% (15.7pp spread)
- The 91.8% peak is an outlier; true performance is closer to ~85%
- Variance is NOT statistical noise — it traces to a specific harness bug in path computation

## Next Steps
- Fix `_shortest_remaining_tool_path` to align with `check_dirgraph_prerequisites`
- This single fix should eliminate the dead-loop failure mode affecting 13/17 Repro4 failures
- After fix, re-run to verify variance reduction
- Target: consistent 90%+ across multiple runs

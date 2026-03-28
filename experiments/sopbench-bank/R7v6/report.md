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

## Next Steps
- 分析剩余 11 个失败任务，特别是 missing_action 5 个
- 考虑针对 constraint_violation 和 action_call_error 做进一步修复

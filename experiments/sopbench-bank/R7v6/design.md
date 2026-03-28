# R7v6 Design — Harness Fixes

## Problem
R7v5 有 15 个失败任务，其中 dag_violation 4 个、missing_action 8 个。Agent 在遇到 DAG 前置条件错误时不知道具体需要哪些动作，导致放弃或走错路径。

## Approach
1. **constraint_precheck_refusal_gate**: 在 agent 尝试执行动作前检查前置条件，如果不满足则返回精确的错误信息
2. **DAG prereq 错误信息增强**: 不再只说"前置条件未满足"，而是列出具体需要先执行的 action 名称
3. **Auth prereq 特殊处理**: 对需要 admin 认证的动作，错误信息明确提到 `authenticate_admin_password`
4. **Commit-to-finish 强化**: 更强的引导让 agent 坚持完成任务

## Expected Outcome
dag_violation 应大幅减少，missing_action 也应因更好的引导而减少。

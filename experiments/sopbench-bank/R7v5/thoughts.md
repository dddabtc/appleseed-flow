# R7v5 Thoughts

- 移除预算限制反而略降 0.8pp，说明预算不是瓶颈
- 失败分布：missing_action 8 + dag_violation 4 占了 80% 的失败
- dag_violation 4 个是新的关注点——agent 没有按 DAG 顺序执行前置动作
- 需要在 harness 层面给 agent 更明确的 DAG prereq 提示
- action_call_error 2 个可能是工具调用格式问题

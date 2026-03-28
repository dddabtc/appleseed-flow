# R7v6 Thoughts

- Harness 层面的精确错误提示比任何 prompt 调整都更有效——agent 需要的是可操作的信息，不是更多指令
- dag_violation 从 4 降到 2，说明列出具体 required actions 有效但还不完美
- missing_action 从 8 降到 5，commit-to-finish 强化起了作用
- cancel_credit_card_v3 新增失败值得关注——可能是 harness 修改的副作用
- 91.8% 超过了原始 R7v2 (91.0%)，证明 YAML flow 架构 + 正确的 harness 配置可以超越原始实现
- 剩余 11 个失败中，missing_action 5 个仍是最大类别，需要逐个分析是 step budget 还是 agent 策略问题

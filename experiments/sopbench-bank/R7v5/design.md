# R7v5 Design — Budget Unlimited

## Problem
R7v4 得分 89.6%，仍低于原始 R7v2 (91.0%)。怀疑 --max-cost-usd $50 的默认预算限制可能导致部分复杂任务提前终止。

## Approach
将 --max-cost-usd 默认值从 $50 改为 None（无限制），测试是否有任务因预算耗尽而失败。

## Expected Outcome
如果预算是瓶颈，分数应提升；否则可排除此因素。

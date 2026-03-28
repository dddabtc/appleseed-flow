# R7v4 Design — Verbalization Fix

## Problem
R7v2 YAML flow port (v2) 得分 87.3%，低于原始 R7v2 的 91.0%。
怀疑 constraint verbalization 和 tool filtering 引入了不必要的 prompt 内容。

## Approach
关闭 verbalize_constraints 和 use_filtered_tools，测试是否提升分数。

## Expected Outcome
如果 prompt 膨胀是主要原因，分数应回升至接近 91.0%。

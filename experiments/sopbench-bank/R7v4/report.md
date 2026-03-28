# R7v4 Report — Verbalization Fix

## Hypothesis
修复 constraint verbalization 和 tool filtering。YAML flow 版本默认不做 verbalize_constraints / use_filtered_tools，避免不必要的 prompt 膨胀。

## Modifications
- `verbalize_constraints` 默认关闭
- `use_filtered_tools` 默认关闭
- Commit: b3899ee

## Results
- Score: 120/134 = 89.6%
- Baseline (R7v2 YAML v2): 117/134 = 87.3%
- Delta: +3 tasks (+2.3pp)

## Verdict
EXPLORE — 改善了 2.3pp，但未超过原始 R7v2 (91.0%)

## Next Steps
- 移除预算门控限制 → R7v5

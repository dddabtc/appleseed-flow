# R1 Results — Appleseed Flow SOP Injection

Date: 2026-03-24
Hypothesis: appleseed-flow deterministic SOP encoding reduces incorrect actions and constraint violations

## Summary

R1 react: **71.64%** (+4.48pp vs baseline 67.16%) ✅
R1 fc: **broken** (wrapper script issue, not intervention failure)

## React Comparison

| Metric | Baseline | R1 | Delta |
|---|---|---|---|
| Pass rate | 67.16% | 71.64% | **+4.48pp** |
| tool_call_errors | 2 | 0 | **-2** |
| constraint_violations | 24 | 14 | **-10 (-42%)** |
| dirgraph_violations | 31 | 18 | **-13 (-42%)** |
| incorrect_action_calls | 20 | 25 | **+5 (+25%)** |
| database_mismatches | 7 | 7 | 0 |

## What worked

- SOP injection improved verification-before-action behavior
- The model now checks `internal_check_username_exist` before actions
- The model now checks `internal_get_credit_score` before credit card applications
- Tool call formatting errors eliminated entirely

## What regressed

- Incorrect action calls increased by 5
- Likely cause: model being too conservative due to strict SOP instructions
- May be fixable with better prompt calibration

## FC issue

- Wrapper script causes 100% failure rate in fc mode
- The dummy-user-agent bug hits every fc task
- This is a script issue, not an intervention issue
- Need to fix the wrapper before running R2 fc

## Artifact paths

- R1 react output: `/home/ubuntu/clawd/.tmp/SOPBench/output_appleseed_flow_r1/bank/ast_appleseed-flow-R1-mode_react-dep_full-fmt_structured-tool_full-shuffle_False.json`
- R1 react eval: `/home/ubuntu/clawd/.tmp/SOPBench/output_appleseed_flow_r1/eval_log_R1_react.txt`
- R1 react log: `/home/ubuntu/clawd/experiments/appleseed-flow-sopbench-bank/autoresearch-project/r1_react_run.log`

## R2 Hypothesis

The SOP injection works but is too aggressive on verification. R2 should:
- Keep the verification-before-action pattern
- Reduce the strictness to avoid over-conservatism
- Focus on the top failure class: incorrect_action_calls (+5)

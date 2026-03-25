# SOPBench Bank Experiment Results

## Baseline (裸跑, qwen3.5:9b, 134 tasks)

| Mode | Pass Rate | Failures |
|------|-----------|----------|
| react | 67.16% | 44 |
| fc | 59.70% | 54 |

### Failure Breakdown (react)
- dirgraph_violations: 31
- constraint_violations: 24
- incorrect_action_calls: 20
- database_mismatches: 7
- tool_call_errors: 2

### Failure Breakdown (fc)
- incorrect_action_calls: 36
- constraint_violations: 30
- dirgraph_violations: 20
- database_mismatches: 8
- tool_call_errors: 1

## Rounds

| Round | Mode | Pass Rate | vs Baseline | Verdict |
|-------|------|-----------|-------------|---------|
| R1 | react | 71.64% | +4.48pp | CONDITIONAL_ACCEPT |
| R1 | fc | BROKEN | N/A | FC wrapper crash |
| R2 | react | 61.94% | -9.70pp | REJECT |
| R2 | fc | incomplete | N/A | Killed 105/134 |
| R3 | — | ready | — | FC fix + dirgraph + constraint injection |

## Optimization Target
NOT JSON formatting. Main opportunities:
1. action selection correctness
2. constraint satisfaction
3. dirgraph / procedure-order compliance

## Artifact Paths
- SOPBench outputs: ~/.tmp/SOPBench/output_136_bank/
- react: ~/.tmp/SOPBench/output_136_bank/bank/ast_qwen3.5:9b-mode_react-dep_full-fmt_structured-tool_full-shuffle_False.json
- fc: ~/.tmp/SOPBench/output_136_bank/bank/ast_qwen3.5:9b-mode_fc-dep_full-fmt_structured-tool_full-shuffle_False.json

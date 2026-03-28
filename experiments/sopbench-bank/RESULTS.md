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
| R3 | - | ready | - | FC fix + dirgraph + constraint injection |

## R7 Series (Honest Baseline, post-cheat removal)

| Round | Score | vs Native (72.4%) | Key Change | Verdict |
|-------|-------|-------------------|------------|---------|
| R7v2 | 122/134 = 91.0% | +18.6pp | Constraint gate at early-done layer | ACCEPT |
| R7v3 | 118/134 = 88.1% | +15.7pp | Production mode: inject + audit + retry | ACCEPT |
| R7v5 | 119/134 = 88.8% | +16.4pp | Baseline for R7v6 | ACCEPT |
| R7v6 R1 | 123/134 = 91.8% | +19.4pp | Harness fixes: DAG prereq + commit-to-finish | ADOPT |
| R7v6 Rerun | 102/134 = 76.1% | +3.7pp | Reproducibility test | High variance |
| R7v6 Repro4 | 117/134 = 87.3% | +14.9pp | Autoresearch control retest | REJECT (gate) |

### R7v6 Multi-Run Summary
- Mean: 85.1% (342/402)
- Range: 76.1% — 91.8%
- Root cause: `_shortest_remaining_tool_path` / `check_dirgraph_prerequisites` contradiction → dead loops

## Optimization Target
NOT JSON formatting. Main opportunities:
1. action selection correctness
2. constraint satisfaction
3. dirgraph / procedure-order compliance

## Artifact Paths
- SOPBench outputs: ~/.tmp/SOPBench/output_136_bank/

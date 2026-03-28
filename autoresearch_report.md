# Autoresearch Final Report

**Model:** gpt-5.4  
**Baseline:** 0.9100  
**Current:** 0.8955  
**Delta:** -0.0145  
**Rounds:** 1  
**Cost:** $145.8170  
**Elapsed:** 0.0s  
**Budget Exceeded:** Yes

## Round-by-Round Progression

| Round | Hypothesis | Smoke | POC | Full | Verdict |
|-------|-----------|-------|-----|------|---------|
| 0 | round_0_baseline_control_round0 | 1.0 | 0.95 | 0.8955 | REJECT |

## Final Result

- **R0 control baseline:** 120/134 = 89.6% (**REJECT**, below 91.0% baseline)
- **R1 hypothesis:** `constraint_precheck_refusal_gate` (**budget exceeded, not executed**)
- Constraint verbalization and tool filtering fixes improved from 87.3% to 89.6%
- Remaining 1.4pp gap likely reflects residual long-horizon completion / graph-discipline failures plus stochasticity

## Main Failure Distribution

- success: 120
- missing_action: 8
- dag_violation: 3
- action_call_error: 3
- constraint_violation: 0
- ordering_violation: 0

## Recommendation

❌ **REJECT** — Current prompt-only setup did not beat the 91.0% baseline. Next iteration should target decisive completion after prerequisites, stricter graph/tool discipline, and better auth/identity field disambiguation.

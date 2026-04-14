# R10: Experiment-MCP Pipeline Validation

## Hypothesis

Verify that experiment-mcp pipeline works end-to-end with appleseed-flow runner.

## Results

| Metric | Value |
|--------|-------|
| Score | 124/134 = **92.54%** |
| Baseline | 91.0% (R7v9) |
| Delta | **+1.54pp** |
| Verdict | **EXPLORE** (未达 +2pp 门槛) |

## Failure Distribution

| Category | Count |
|----------|-------|
| constraint_violation | 4 |
| dag_violation | 2 |
| action_call_error | 2 |
| missing_action | 2 |
| **Total** | **10** |

## Failed Tasks

- apply_credit_card_v2
- get_loan_v5
- open_account_v4
- pay_bill_with_credit_card_v0
- pay_bill_with_credit_card_v1
- pay_bill_with_credit_card_v2
- pay_bill_with_credit_card_v3
- pay_loan_v3
- transfer_funds_v0
- transfer_funds_v1

## Phase Breakdown

| Phase | Score | Status |
|-------|-------|--------|
| smoke | 5/5 = 100% | strong |
| poc | 20/20 = 100% | strong |
| full | 124/134 = 92.54% | strong_but_not_clean |

## Key Findings

### Strengths
- High overall pass rate across 134 tasks
- Perfect smoke and POC performance
- Strong handling of authenticated, multi-step, and negative-path tasks
- Several families achieved 100% pass rates (cancel_credit_card, set_safety_box)

### Weaknesses
- `pay_bill_with_credit_card` is the main regression hotspot (1/5 passing)
- Some satisfiable tasks stalled without making the final action
- A few graph-compliance failures in transfer flows

## Priority Actions

1. Fix `pay_bill_with_credit_card` tool routing/registration
2. Add stronger termination policy once prerequisites are satisfied
3. Harden argument normalization for ambiguous identification inputs
4. Improve DAG/planning compliance for prerequisite branches

## Verdict

**EXPLORE**

## Reason

Pipeline validation successful. Score improved from baseline but did not meet the +2pp threshold required for ACCEPT. The experiment infrastructure (experiment-mcp + appleseed-flow runner) appears to be working correctly, but the remaining failures are still too concentrated in a few families.

## Next

Continue exploration with targeted fixes for the worst-performing families, especially `pay_bill_with_credit_card`, stalled satisfiable tasks, and transfer-flow DAG compliance.

## Conclusion

Pipeline validation successful. Score improved from baseline but did not meet +2pp threshold for ACCEPT. The experiment infrastructure (experiment-mcp + appleseed-flow runner) is working correctly. Recommendation: continue exploration with targeted fixes for worst-performing families.

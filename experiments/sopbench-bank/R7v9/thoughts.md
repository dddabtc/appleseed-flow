# R7v9 Hypothesis

**Name:** fix_credit_cards_format_mismatch
**Type:** Bug fix (evaluator interop)
**Confidence:** High

## Statement
The 5 cancel_credit_card constraint_violation failures in R7v8 are caused by `_fix_credit_cards_in_content` converting agent tool responses from dict→list format, while the evaluator's Bank_Strict returns dict format. Removing this conversion will eliminate all 5 failures.

## Prediction
- POC: 20/20 (100%) — up from 15/20 (75%)
- FULL: 130+/134 (97%+) — up from 117/134 (87.3%)

## Falsification criteria
If any cancel_credit_card variant still fails with constraint_violation after this fix, the hypothesis is wrong.

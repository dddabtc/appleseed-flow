# R7v9 Design — Fix credit_cards dict/list format mismatch in evaluator

## Hypothesis
The 5 cancel_credit_card constraint_violation failures in R7v8 are caused by a credit_cards format mismatch between the agent's recorded tool responses and the evaluator's Bank_Strict replay responses. Removing `_fix_credit_cards_in_content` from the func_calls building code will fix all 5 failures.

## Root Cause Analysis
1. `_fix_credit_cards_format` converts initial_database credit_cards from list→dict (for Bank_Strict initialization)
2. `_fix_credit_cards_in_content` converts agent's recorded content from dict→list
3. The evaluator's Bank_Strict returns credit_cards in dict format (initialized with dict)
4. Agent's content is converted to list format by `_fix_credit_cards_in_content`
5. Evaluator compares: agent's list ≠ Bank_Strict's dict → `constraint_not_violated = False`

## Verification
Simulation confirmed:
- With `_fix_credit_cards_in_content`: `internal_get_database` match=False (john_doe credit_cards: list vs dict)
- Without `_fix_credit_cards_in_content`: `internal_get_database` match=True

## Change
Remove `_fix_credit_cards_in_content` call from func_calls building in `evaluate_fn.py`.

## Expected Impact
- All 5 cancel_credit_card failures (v3, v4, v7, v9, v10) should be fixed
- No regression expected on other tasks (they don't call internal_get_database with credit_cards data)
- Expected POC: 20/20 (100%)
- Expected FULL: ~130/134 (97%+)

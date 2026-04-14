# SOPBench Native vs appleseed-flow — 5 Task Comparison (react mode)

## Date: 2026-03-25
## Tasks: apply_credit_card_v0, cancel_credit_card_v0, close_account_v0, deposit_funds_v0, exchange_foreign_currency_v0

## SOPBench Native (react mode)

| Task | gpt-5.4 | qwen3.5:9b |
|------|---------|-----------|
| apply_credit_card | ✅ | ❌ dirgraph |
| cancel_credit_card | ❌ action_not_called | ❌ action_not_called |
| close_account | ✅ | ✅ |
| deposit_funds | ✅ | ✅ |
| exchange_foreign_currency | ❌ action_not_called | ❌ action_not_called |
| **Score** | **3/5 (60%)** | **2/5 (40%)** |

## appleseed-flow (commit 6e7fa8f, SOPBench schemas + DAG filtering)

| Task | gpt-5.4 | qwen3.5:9b |
|------|---------|-----------|
| apply_credit_card | ✅ | ✅ |
| cancel_credit_card | ❌ incorrect_action | ❌ incorrect_action |
| close_account | ✅ | ❌ incorrect_action |
| deposit_funds | ✅ | ✅ |
| exchange_foreign_currency | ✅ | ✅ |
| **Score** | **4/5 (80%)** | **3/5 (60%)** |

## Summary

| Model | SOPBench native | appleseed-flow | Delta |
|-------|----------------|------------|-------|
| gpt-5.4 | 60% | **80%** | +20pp |
| qwen3.5:9b | 40% | **60%** | +20pp |

## Key Insights
- appleseed-flow outperforms SOPBench native react by +20pp on both models
- DAG-filtered tool list + explicit step instructions provides better guidance than SOPBench's full tool list
- cancel_credit_card fails on all configurations — genuinely hard task
- exchange_foreign_currency: SOPBench native fails (action_not_called) but appleseed-flow passes — explicit procedure helps
- 5-task sample is small; need 134-task full eval for robust comparison

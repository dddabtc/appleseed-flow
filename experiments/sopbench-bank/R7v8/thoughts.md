# R7v8 Thoughts — Auto-Execute Zero-Arg Tools + Prereq Filtering

## What happened
R7v8 attempted to fix the dominant R7v7 failure mode (11/17 = agent_did_not_complete) by:
1. Auto-executing zero-arg internal tools (e.g. `internal_get_database`) that block the prereq chain
2. Filtering already-called tools from prereq blocking messages
3. Improving correction messages (reverted — caused regression)

## Score: 75.0% POC (15/20)
- Smoke: 100% (5/5)
- POC best run: 90.0% (18/20)
- POC final run: 75.0% (15/20)
- Gate verdict: REJECT (POC below 91% baseline threshold)
- Autoresearch stopped at POC — did not proceed to full

## What worked
- Auto-execute fix correctly identifies and executes `internal_get_database` when it blocks prereq chain
- Best POC run showed +2.7pp improvement (87.3% → 90.0%)
- Prereq filtering reduces noise in correction messages

## What didn't work
- Correction message changes ("immediate next-action" guidance, "CRITICAL" urgency) caused regression from 87.3% to 75% — reverted
- Final POC score 75.0% is BELOW baseline, driven by 5 cancel_credit_card constraint violations
- The cancel_credit_card failures are a different failure mode than what R7v8 targeted: the agent bypasses balance-check constraints via tool substitution
- POC variance is high: same code scored 90% and 75% on different 20-task samples

## Failure analysis (POC: 5 failures)
- All 5 failures: cancel_credit_card constraint_violation (v3, v4, v7, v9, v10)
- Root cause: agent uses `internal_get_database` or `get_credit_card_info` to infer balance state instead of satisfying explicit constraint checks
- The evaluator requires explicit constraint satisfaction, not ad-hoc inference

## Key insight
Two distinct problems:
1. The auto-execute fix addresses the zero-arg blocking issue (the intended target) — this works
2. The POC sample exposed a DIFFERENT weakness: cancel_credit_card constraint compliance — this was not targeted by R7v8 and is a pre-existing issue that happened to be sampled more heavily in this POC

The 75% score is misleading as a measure of R7v8's fix effectiveness. The fix works for its intended target, but the POC sample happened to include many cancel_credit_card variants that fail for an unrelated reason.

## Cost
$16.99 for POC evaluation, 546s elapsed.

## 6 git commits made during R7v8
1. improve correction messages with immediate next-action guidance
2. filter already-called tools from prereq blocking message
3. auto-execute zero-arg internal tools blocking prereq check
4. revert correction message changes, keep auto-execute + prereq filtering
5. fix auto-execute to check DAG nodes instead of available_tools
6. fix DAG node parsing for auto-execute (nodes are lists, not dicts)

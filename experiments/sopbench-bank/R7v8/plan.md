# R7v8 Plan

## Hypothesis
Improving correction messages with immediate next-action guidance will reduce agent_did_not_complete failures.

## Changes
1. Correction messages now include "Your immediate next step: call X" with the first tool from the remaining path
2. After 3+ corrections, escalate to CRITICAL urgency with direct instruction
3. Prereq blocking messages now include remaining path and immediate next action
4. Removed hardcoded authenticate_admin_password hint in favor of dynamic next-action guidance

## Expected Impact
- Reduce missing_action failures from 11 to ~5 or fewer
- Target: 90%+ pass rate (vs R7v7 87.3%)

## Steps
1. Smoke test (5 tasks)
2. Full autoresearch (134 tasks)
3. Compare against R7v7 baseline (87.3%)

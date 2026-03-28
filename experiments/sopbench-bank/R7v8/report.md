# R7v8 Experiment Report

## Summary
- **Baseline (R7v7):** 87.3% (117/134)
- **R7v8 POC (best run):** 90.0% (18/20) — with auto-execute + prereq filtering + R7v7 correction messages
- **R7v8 POC (final run):** 75.0% (15/20) — same code, different POC sample
- **Autoresearch verdict:** REJECT (POC below 91% baseline threshold)
- **Cost:** $16.99
- **Elapsed:** 546s

## Changes Made
1. **Auto-execute zero-arg internal tools** (e.g. `internal_get_database`): When the agent tries to call the target action but is blocked by a zero-arg internal tool in the prereq chain, automatically execute it and retry the prereq check.
2. **Filter already-called tools from prereq blocking message**: The prereq message now only shows truly missing tools, not ones the agent already called.
3. **Correction message improvements** (reverted): Tried "immediate next-action" guidance and "CRITICAL" urgency — caused regression from 87.3% to 75%, reverted to R7v7 format.

## Failure Analysis

### R7v7 Failures (17/134)
- `agent_did_not_complete` (missing_action): 11 tasks
- `constraint_violation`: 2 tasks
- `dag_violation`: 2 tasks
- `action_call_error`: 2 tasks

### Root Cause: Zero-arg internal tool blocking
The dominant failure mode (11/17) is the agent calling 1-2 prereqs, then declaring done repeatedly. The root cause is `internal_get_database` (a zero-arg internal tool) blocking the prereq chain. The agent can't meaningfully interact with it and ignores correction messages telling it to call it.

### Fix Effectiveness
The auto-execute fix correctly identifies and executes `internal_get_database` when it blocks the prereq chain. In the best POC run, this improved the score from 87.3% to 90.0%. However, the improvement is within the variance of the 20-task POC sample.

### Remaining Failures
Even with the auto-execute fix, the agent still:
1. Calls non-DAG tools (e.g. `internal_check_credit_card_exist`) wasting steps
2. Declares done prematurely when it believes the task should fail (e.g. credit score too low)
3. Ignores correction messages after 3+ attempts

## Git Commits
1. `R7v8: improve correction messages with immediate next-action guidance`
2. `R7v8: filter already-called tools from prereq blocking message`
3. `R7v8: auto-execute zero-arg internal tools blocking prereq check`
4. `R7v8: revert correction message changes, keep auto-execute + prereq filtering`
5. `R7v8: fix auto-execute to check DAG nodes instead of available_tools`
6. `R7v8: fix DAG node parsing for auto-execute (nodes are lists, not dicts)`

## Conclusion
The auto-execute fix addresses the root cause of the dominant failure mode but the improvement is marginal (+2.7% in best POC). The remaining failures require deeper changes to agent behavior — the agent needs to be taught to follow the DAG path systematically instead of making independent judgments about task completion.

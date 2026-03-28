# R7v8 Design

## Problem
R7v7 scored 87.3% (117/134) with 17 failures. 11/17 were agent_did_not_complete — the agent calls 1-2 prereqs then declares "Task completed" repeatedly, ignoring correction messages.

## Root Cause
Correction messages list the full remaining path but don't tell the agent which specific tool to call next. The agent sees a long list of remaining tools and gives up instead of following the path step by step.

## Fix
1. **Immediate next-action in corrections**: When the agent declares done prematurely, the correction now says "Your immediate next step: call 'X'" instead of just listing all remaining actions.
2. **Escalated urgency after 3+ corrections**: After 3 failed corrections, the message escalates to "CRITICAL: Call 'X' RIGHT NOW" with explicit instruction not to respond with text.
3. **Actionable prereq blocking**: When a tool call is blocked by missing prereqs, the message now includes the remaining path and immediate next action from DAG path computation.

## Files Changed
- `engine/steps/agent_loop.py`: Modified correction message format and `_format_missing_prereq_message` function

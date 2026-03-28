# R7v7 Thoughts — Parameter-Aware Path Computation Fix

## What happened
The parameter-aware matching fix in `_shortest_remaining_tool_path` aligned path computation with `check_dirgraph_prerequisites`. This eliminated the contradictory guidance dead loop that caused 13/17 failures in R7v6's Repro4 run.

## Score: 87.3% (117/134)
- Smoke: 100% (5/5)
- POC: 95.0% (19/20)
- Full: 87.3% (117/134)
- Gate verdict: REJECT (delta -3.69pp vs 91% baseline, within noise)

## What worked
- The fix is mechanically correct: path computation and prereq checking now use identical matching logic
- Eliminated the specific dead-loop failure mode where same-named tools with different parameter bindings caused contradictory guidance
- +2.2pp improvement over R7v6 mean (85.1% → 87.3%)
- Completion rate improved ~3pp (from ~80% to 82.8%)

## What didn't work
- Score still below 91% baseline threshold → REJECT
- 17 failures remain, dominated by a NEW failure mode: agent sees correct remaining path but doesn't follow it
- transfer_funds tasks: agent tries to call transfer_funds directly instead of following login_user → get_account_balance → internal_get_database → transfer_funds chain
- This is an agent behavior problem, not a harness bug

## Failure distribution
- missing_action (agent_did_not_complete): 11
- constraint_violation: 2
- dag_violation: 2
- action_call_error: 2

## Key insight
Fixing the harness bug revealed the next layer of the problem: the agent doesn't reliably follow multi-step prerequisite chains even when correctly told what to do. The path message says "call X → Y → Z" but the agent skips to Z. This is a prompt engineering / agent behavior problem that requires a different approach than code fixes.

## Cost
$141.23 for full 134-task evaluation, 3784s elapsed.

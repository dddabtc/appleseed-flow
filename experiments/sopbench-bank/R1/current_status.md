# Current Status

status: reject
updated_at: 2026-03-28T04:08:40.820127+00:00
experiment_id: R1
hypothesis: round_1_constraint_refusal_single_change
benchmark: sopbench-bank
round: 1
progress: 
verdict: REJECT
reason: Regression detected: delta=-0.3100. Rolling back.

## Blockers
- 

## Notes
- expected_direction: PoC score should improve by reducing false positive tool executions on constrained examples; smoke should stay roughly flat because the change is narrow and only activates when constraints clearly block the requested action.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: Refine prompt and tool-use guidance before scaling further.

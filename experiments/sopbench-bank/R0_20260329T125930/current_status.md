# Current Status

status: reject
updated_at: 2026-03-29T13:00:12.562438+00:00
experiment_id: R0
hypothesis: round_0_full_compliance_protocol_initial_probe
benchmark: sopbench-bank
round: 0
progress: 
verdict: REJECT
reason: Regression detected: delta=-0.9100. Rolling back.

## Blockers
- 

## Notes
- expected_direction: Slight improvement or flat performance: remaining failures at a 0.91 baseline are likely edge cases involving missed constraints, off-procedure calls, invented arguments, or schema slips, all of which this protocol directly targets; downside risk is reduced flexibility on otherwise easy cases.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: Refine prompt and tool-use guidance before scaling further.

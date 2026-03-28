# Current Status

status: reject
updated_at: 2026-03-28T04:03:21.122710+00:00
experiment_id: R0
hypothesis: round_0_round0_baseline_control
benchmark: sopbench-bank
round: 0
progress: 
verdict: REJECT
reason: Regression detected: delta=-0.1100. Rolling back.

## Blockers
- 

## Notes
- expected_direction: Score should stay roughly flat; the value is informational rather than improvement-seeking, and it creates a trustworthy comparison point for later single-change hypotheses.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: Refine prompt and tool-use guidance before scaling further.

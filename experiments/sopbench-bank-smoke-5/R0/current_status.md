# Current Status

status: reject
updated_at: 2026-03-29T11:50:19.737591+00:00
experiment_id: R0
hypothesis: round_0_baseline_control_round0
benchmark: sopbench-bank-smoke-5
round: 0
progress: 
verdict: REJECT
reason: Regression detected: delta=-0.1100. Rolling back.

## Blockers
- 

## Notes
- expected_direction: Score should stay near 0.91; the main improvement is decision quality for later rounds by reducing uncertainty about baseline stability and preventing premature prompt overfitting.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: Refine prompt and tool-use guidance before scaling further.

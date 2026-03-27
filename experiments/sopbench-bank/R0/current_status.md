# Current Status

status: reject
updated_at: 2026-03-27T21:14:25.808093+00:00
experiment_id: R0
hypothesis: round_0_control_baseline_round0
benchmark: sopbench-bank
round: 0
progress: 
verdict: REJECT
reason: Budget exceeded at sota_scan: $60.2188 > $50.0000

## Blockers
- 

## Notes
- expected_direction: Score should stay near 0.91; this improves decision quality for later rounds by separating natural run-to-run variance from real hypothesis effects.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: Refine prompt and tool-use guidance before scaling further.

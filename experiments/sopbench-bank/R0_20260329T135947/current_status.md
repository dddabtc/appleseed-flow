# Current Status

status: reject
updated_at: 2026-03-29T14:35:05.958043+00:00
experiment_id: R0
hypothesis: round_0_round0_baseline_control
benchmark: sopbench-bank
round: 0
progress: 
verdict: REJECT
reason: Regression detected: delta=-0.0816. Rolling back.

## Blockers
- 

## Notes
- expected_direction: Score should stay approximately flat if the benchmark is stable; any meaningful movement will tell us whether later gains or drops are due to hypothesis changes rather than run noise.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: Refine prompt and tool-use guidance before scaling further.

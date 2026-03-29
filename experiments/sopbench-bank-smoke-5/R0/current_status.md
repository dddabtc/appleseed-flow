# Current Status

status: reject
updated_at: 2026-03-29T10:54:30.861660+00:00
experiment_id: R0
hypothesis: round_0_round0_baseline_control
benchmark: sopbench-bank-smoke-5
round: 0
progress: 
verdict: REJECT
reason: Regression detected: delta=-0.1100. Rolling back.

## Blockers
- 

## Notes
- expected_direction: Score should stay roughly flat; this confirms whether 0.91 is stable and gives a cleaner reference point for attributing gains or regressions from the first actual intervention.
- evidence_summary: Fallback heuristic analysis generated because the LLM deep-analysis step failed.
- next_step: {'answer': 'Do not scale yet; first tighten planner/prompt/tool-use rules so that any action involving multiple entities requires explicit validation of every entity-specific prerequisite before execution, then rerun smoke and a focused multi-entity regression set.', 'evidence': {'recommendation': 'abort', 'recommended_next_move_in_fallback': 'explore', 'failure_summary': {'primary_failure_mode': 'dirgraph_violation', 'failure_count': 1}, 'sample_sizes': {'smoke': 5, 'poc': 20, 'full': 7}}, 'proposed_actions': ['Add explicit symmetric precondition rules for source/destination style arguments.', 'Instrument planner traces to confirm both branches of same-type entity checks are expanded.', 'Create targeted tests for multi-entity DAG compliance, especially transfers and paired-user operations.', 'Re-evaluate efficiency after correctness fixes because redundant tool usage may indicate planner weakness.'], 'interpretation': 'The current evidence is enough to justify remediation and focused retesting, but not enough to support broader rollout.'}

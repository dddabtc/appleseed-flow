# Current Status

**Last updated:** 2026-03-28
**Current round:** R7v8 (SOPBench Bank)
**Status:** ✅ Complete — REJECT (no improvement over baseline)

## What happened
- R7v7 baseline: 87.3% (117/134)
- R7v8 hypothesis: auto-execute zero-arg internal tools + filter already-called tools from prereq messages
- R7v8 POC (best): 90.0% (18/20) — marginal improvement
- R7v8 POC (final autoresearch): 75.0% (15/20) — variance in 20-task sample
- Autoresearch verdict: REJECT
- Cost: $16.99

## Key findings
- Dominant failure mode: agent calls 1-2 prereqs then declares done repeatedly (11/17 failures)
- Root cause: `internal_get_database` (zero-arg internal tool) blocks prereq chain
- Auto-execute fix addresses root cause but improvement is marginal
- Correction message changes (immediate next-action, CRITICAL urgency) caused regression — reverted
- `available_tools` only contains target action, not internal tools
- DAG nodes are `[name, params]` lists, not dicts

## Artifacts
- `experiments/sopbench-bank/R7v8/report.md` — full experiment report
- `experiments/sopbench-bank/R7v8/code/changes.patch` — code diff
- `experiments/sopbench-bank/R7v8/logs/full-run.log` — autoresearch log

## Next step
- Address remaining failure modes: agent calling non-DAG tools, premature done declarations, ignoring corrections
- Consider system prompt changes to make agent follow DAG path more systematically

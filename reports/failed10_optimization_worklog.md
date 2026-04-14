
## $(date '+%Y-%m-%d %H:%M:%S %Z')
- Root-cause found in evaluation bookkeeping: `_evaluate_outcome()` could mark negative-case tasks as passed even when the flow fatally failed before completion, because `passed` mirrored SOPBench `success` without gating on appleseed-flow completion/error state.
- This can inflate/obscure failed-task accounting in focused failed-set validation and misclassify fatal runs as successes.
- Implemented minimal fix: require `task_complete` and no flow error for appleseed-flow `passed`, while preserving raw SOPBench `success` for diagnostics.
- Updated unit test to codify desired semantics for fatal incomplete negative-case tasks.
- Full pytest green: 382 passed.

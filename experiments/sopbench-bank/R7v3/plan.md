# R7v3 Plan

## Goal
Improve SOPBench pass rate by adding two complementary mechanisms:
1. **Prompt-side constraint verbalization** — tell the LLM what constraints exist before it acts
2. **Runtime constraint audit** — block the target action deterministically when constraints fail

## Changes

### compiler.py — constraint verbalization
- Add `_verbalize_constraint_tree()`: converts nested constraint tree to human-readable bullet list
- Add `_build_constraint_verbalization()`: wrapper that tries SOPBench native first, falls back to deterministic verbalizer
- In `compile_agent_loop()`: inject verbalized constraints into system prompt via `constraint_desc`

### agent_loop.py — pre-execution constraint audit
- After arg validation, before tool execution: if tool == target action and constraint gate says "block" with deterministic failures → inject correction observation instead of executing
- Same pattern as DAG prerequisite blocking (Observation + continue)
- Consumes a step, does NOT consume tool_call count
- R7v2 early-done gate preserved as second line of defense

## Non-changes
- SOPBench evaluator untouched
- action_should_succeed not read at runtime
- evaluate_fn compatibility preserved
- max_steps/max_tool_calls semantics preserved

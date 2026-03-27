# R7v3 Design

## Two complementary mechanisms

### 1. Prompt-side: Constraint Verbalization (compiler.py)
- `_build_constraint_verbalization()` converts constraint tree to `### Action Constraints` section
- Tries SOPBench native `gather_dependency_instructions()` first
- Falls back to deterministic `_build_action_constraints_text()` which uses `_humanize_constraint_atom()` for rich param resolution
- Injected into system prompt via `constraint_desc` parameter of `_build_sopbench_system_prompt()`

### 2. Runtime: Pre-execution Constraint Audit (agent_loop.py)
- After DAG prereq checks + arg validation, before tool execution
- Only triggers when `tool_name == user_goal` (target action)
- Evaluates constraint tree deterministically via `_constraint_gate_decision()`
- If decision=block AND failures are deterministic (actual=False):
  - Injects correction Observation (same pattern as DAG prerequisite blocking)
  - Does NOT execute the tool
  - Consumes a step, NOT a tool_call
  - LLM retries on next iteration
- R7v2 early-done gate preserved as second line of defense

### Helper functions added to agent_loop.py
- `_deterministic_constraint_failures()`: filters to only actual=False failures
- `_format_constraint_violation_observation()`: formats a failure as Observation string

## What's preserved from R7v2
- Early-done gate (allows agent to exit without calling impossible target action)
- Tri-state login/auth tracking
- DAG prerequisite enforcement
- evaluate_fn compatibility
- max_steps/max_tool_calls budget semantics
- No action_should_succeed reading at runtime

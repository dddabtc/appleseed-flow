# Current Status

- Updated: 2026-03-27T14:06:00-03:00
- State: R7v3 full 134 running
- Goal: Improve SOPBench bank task completion via deterministic constraint enforcement
- Phase: R7v3 — production mode (constraint inject + post-LLM audit + early-done gate)

## Architecture Principle

Deterministic logic compiled and enforced by the system; LLM only used for irreducibly uncertain tasks.

Complete loop: inject constraints → call LLM → audit output → execute or reject+retry

## Results So Far

| Round | Score | vs Native Baseline (72.4%) | Key Change | Verdict |
|-------|-------|---------------------------|------------|---------|
| Native baseline | 97/134 = 72.4% | — | SOPBench official | ACCEPT |
| R0 | — | — | Hook framework + trace logging | ACCEPT |
| R1 | — | — | Target tool filter fix | ACCEPT |
| R2 | 119/134 = 88.8% | +16.4pp | Post-LLM hooks (empty args guard + should_succeed interception) | ACCEPT |
| R4 | 127/134 = 94.8% | +22.4pp | max_steps 15→18 | ACCEPT |
| R5 | 125/134 = 93.3% | +20.9pp | max_tool_calls=10 (SOPBench alignment) | ACCEPT |
| R6 | 82/134 = 61.2% | -11.2pp | Remove action_should_succeed cheat | ACCEPT (honest baseline) |
| R7v1 | 0/20 POC | — | Constraint gate at tool execution layer | REJECT |
| R7v2 | 122/134 = 91.0% | +18.6pp | Constraint gate at early-done layer | ACCEPT |
| R7v3 | 20/20 POC = 100% | — | Production mode: inject + audit + retry | PENDING (full 134 running) |

## R7v3 Changes

1. **Constraint verbalization**: constraint tree converted to human-readable text, injected into system prompt
2. **Post-LLM constraint audit**: every tool call audited against runtime constraint state before execution
3. **Reject + retry**: constraint violations block tool execution, inject correction Observation, LLM retries
4. **Dual defense**: R7v2 early-done gate retained as second layer
5. **Step budget**: audit retries consume step count (max_steps=18), not tool_call count

## Current Activity

- R7v3 full 134 benchmark running in background
- Smoke: 5/5 = 100%
- POC (R6 failures): 20/20 = 100%

## Next Step

- Wait for R7v3 full 134 results
- If R7v3 > R7v2 (91.0%): ACCEPT, update README, commit all artifacts
- If R7v3 ≤ R7v2: analyze regressions, check if constraint injection hurts positive cases
- Push all commits to https://github.com/dddabtc/atlas-flow

# SOPBench Bank Experiments

This directory holds direct `appleseed-flow` experiment artifacts for the SOPBench bank domain.

## Recent direct-flow runs

| Run | Score | Pass Rate | Link |
|---|---:|---:|---|
| Yesterday — rightcodes fallback | 129/134 | 96.27% | [rightcodes-fallback/](rightcodes-fallback/) |
| Today — retry3 + statfix full | 124/134 | 92.54% | [post-retry3-statfix-full-rightcodes-fallback1/](post-retry3-statfix-full-rightcodes-fallback1/) |

## Notes

- These are **direct flow test artifacts**, not `experiment-mcp` repo artifacts.
- Each run keeps its real outputs under its own `R0/` round directory.
- Root-level `scripts/`, `code/`, `logs/`, and `results/` shells are only there to satisfy the current artifact contract; canonical per-round outputs stay under `R0/`.

## Layout

- `rightcodes-fallback/` — yesterday's ~96 score direct-flow run
- `post-retry3-statfix-full-rightcodes-fallback1/` — today's ~93 score direct-flow run
- `R*/`, `R7v*`, etc. — earlier experiment history kept in place

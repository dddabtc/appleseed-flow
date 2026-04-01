# post-retry3-statfix-full-rightcodes-fallback1 Design

## Base Commit
e8691701632c29d92d2033418a0acc223dc8ddde

## Hypothesis
With request-level retries in experiment-mcp and the periodic-report phase-stat contamination fixed, a fresh full benchmark on right.codes with apiport fallback should provide cleaner monitoring and more robust LLM calls.

## Approach
Run a new full SOPBench bank benchmark using right.codes as primary and apiport as fallback, with request_max_retries=3 for experiment-mcp LLM calls and no auto-commit.

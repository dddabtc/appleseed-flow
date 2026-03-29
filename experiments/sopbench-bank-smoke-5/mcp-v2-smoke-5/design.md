# mcp-v2-smoke-5 Design

## Hypothesis
Validate MCP v2 end-to-end lifecycle returns cleanly with file-based completion detection and auto-reporting on a 5-task SOPBench smoke slice.

## Approach
Run the smoke config unchanged against atlas-flow using gpt-5.4 on right.codes; accept REJECT with a real score as infra success.

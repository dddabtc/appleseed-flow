# tg-smoke Plan

- Hypothesis: For the 5-task smoke benchmark, raise the execution timeout to reduce false failures caused by startup latency, tool handshake delays, or slow end-to-end MCP initialization during validation.
- Telescope: smoke=5, poc=5, full=5
- Runner cwd: /home/ubuntu/clawd/atlas-flow
- Config: /home/ubuntu/practical-autoresearch/experiment-mcp/configs/sopbench-bank-smoke-5.yaml

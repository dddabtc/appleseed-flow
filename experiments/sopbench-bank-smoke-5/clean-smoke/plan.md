# clean-smoke Plan

- Hypothesis: Raise the per-task execution timeout to reduce false failures caused by MCP v2 startup, tool handshake, or network jitter in the 5-task smoke benchmark.
- Telescope: smoke=5, poc=5, full=5
- Runner cwd: /home/ubuntu/clawd/appleseed-flow
- Config: /home/ubuntu/practical-autoresearch/experiment-mcp/configs/sopbench-bank-smoke-5.yaml

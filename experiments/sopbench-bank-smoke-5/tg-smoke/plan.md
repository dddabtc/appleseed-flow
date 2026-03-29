# tg-smoke Plan

- Hypothesis: Raise the task execution timeout for the 5-task smoke benchmark so that transient startup or tool-latency delays do not cause avoidable failures in MCP v2 end-to-end validation.
- Telescope: smoke=5, poc=5, full=5
- Runner cwd: /home/ubuntu/clawd/atlas-flow
- Config: /home/ubuntu/practical-autoresearch/experiment-mcp/configs/sopbench-bank-smoke-5.yaml

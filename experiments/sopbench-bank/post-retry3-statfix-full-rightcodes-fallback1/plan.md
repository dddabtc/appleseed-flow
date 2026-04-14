# post-retry3-statfix-full-rightcodes-fallback1 Plan

- Hypothesis: With request-level retries in experiment-mcp and the periodic-report phase-stat contamination fixed, a fresh full benchmark on right.codes with apiport fallback should provide cleaner monitoring and more robust LLM calls.
- Telescope: smoke=5, poc=20, full=134
- Runner cwd: /home/ubuntu/clawd/appleseed-flow-main
- Config: /home/ubuntu/practical-autoresearch/experiment-mcp/configs/sopbench-bank.yaml

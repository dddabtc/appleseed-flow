# rightcodes-fallback-full134-mcp-20260401-192643 Design

## Base Commit
a18c8d9f481c2036ee2b3ae7e8be5f6c13e8c167

## Hypothesis
Baseline full-134 recheck using right.codes as primary OpenAI-compatible endpoint with apiport fallback, isolated under fresh inner/outer experiment directories.

## Approach
Run experiment-mcp ``run_full_experiment`` with sopbench-bank.yaml telescope and artifacts layout; inject runner + MCP ``llm`` credentials from sopbench-bank-full134-latestfailed10.yaml; fresh benchmark name and project-dir per timestamp.

# smoke5-mcp-20260401-174023 Design

## Base Commit
e839d05712f2f78406397ccc261fee26fe94292d

## Hypothesis
Five-task smoke pass to validate MCP orchestration + appleseed-flow runner wiring.

## Approach
Run experiment-mcp ``run_full_experiment`` with sopbench-bank-smoke-5 config: smoke/POC/full sizes are all 5 and runner_command already pins five task IDs; fresh inner/outer dirs per timestamp.

# R7v7 Design — Parameter-Aware Path Computation Fix

## Problem
R7v6 multi-run analysis revealed 15.7pp variance (76.1%–91.8%) traced to a specific harness bug:
`_shortest_remaining_tool_path` uses name-only matching but `check_dirgraph_prerequisites` uses
parameter-aware matching. When the same tool appears with different parameter bindings in a DAG
(e.g. `login_user` for source vs destination username in transfer_funds), the path computation
gives contradictory guidance → agent dead loops until max_steps.

13/17 Repro4 failures were `agent_did_not_complete` caused by this mechanism.

## Fix (commit 605b8a3)
- Import `_params_match` and `_tool_params` from `dag_engine`
- Rewrite `_shortest_remaining_tool_path` to accept `(name, args)` tuples + `func_param_mapping`
- Use `_params_match` for node satisfaction check (same logic as `check_dirgraph_prerequisites`)
- Update call site to pass `called_with_args` tuples instead of name-only strings

## Expected Outcome
- Eliminate dead-loop failure mode on graph-heavy tasks (transfer_funds, cancel_credit_card, etc.)
- Reduce variance significantly (path computation and prereq checking now agree)
- Target: consistent 90%+ across multiple runs

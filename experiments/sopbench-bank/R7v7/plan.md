# R7v7 Plan

1. Fix `_shortest_remaining_tool_path` to use parameter-aware matching (aligned with `check_dirgraph_prerequisites`)
2. Run smoke test (5 tasks) to verify fix works
3. Run full autoresearch (134 tasks)
4. Verify variance reduction — target consistent 90%+ across runs
5. Compare against R7v6 multi-run mean (85.1%)

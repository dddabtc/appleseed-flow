# SOPBench Bank Baseline Report

Date: 2026-03-24
Model: `qwen3.5:9b`
Host: `http://192.168.1.136:11434/v1`
Domain: `bank`
Order: `react` then `fc`

---

## Summary

Baseline is complete.

- `react`: **67.16%** pass rate
- `fc`: **59.70%** pass rate

Current ordering:
- `react` > `fc`

This means the first appleseed-flow autoresearch round should treat `react` as the stronger starting mode on this setup.

---

## React Baseline

Pass rate:
- `0.6716417910447762`
- **67.16%**

Failures:
- `44 / 134`

Error breakdown:
- `tool_call_errors`: `2`
- `constraint_violations`: `24`
- `database_mismatches`: `7`
- `dirgraph_violations`: `31`
- `incorrect_action_calls`: `20`

Interpretation:
- Tool-call formatting errors are real but not dominant.
- Main weaknesses are structural/task-policy failures:
  - dirgraph
  - constraint handling
  - action selection

---

## FC Baseline

Pass rate:
- `0.5970149253731343`
- **59.70%**

Failures:
- `54 / 134`

Error breakdown:
- `tool_call_errors`: `1`
- `constraint_violations`: `30`
- `database_mismatches`: `8`
- `dirgraph_violations`: `20`
- `incorrect_action_calls`: `36`

Interpretation:
- FC reduced raw tool-call errors slightly.
- But FC is worse overall because incorrect action calls and constraint failures remain high.

---

## Main Conclusion

The primary optimization target for appleseed-flow should **not** be only JSON / tool-call formatting.

The bigger opportunities are:
1. action selection correctness
2. constraint satisfaction
3. dirgraph / procedure-order compliance

That should guide the first autoresearch hypotheses.

---

## Artifact Paths

SOPBench repo:
- `/home/ubuntu/clawd/.tmp/SOPBench`

Outputs:
- `react`: `/home/ubuntu/clawd/.tmp/SOPBench/output_136_bank/bank/ast_qwen3.5:9b-mode_react-dep_full-fmt_structured-tool_full-shuffle_False.json`
- `fc`: `/home/ubuntu/clawd/.tmp/SOPBench/output_136_bank/bank/ast_qwen3.5:9b-mode_fc-dep_full-fmt_structured-tool_full-shuffle_False.json`

Logs:
- `react`: `/home/ubuntu/clawd/.tmp/SOPBench/logs/bank_react.log`
- `fc`: `/home/ubuntu/clawd/.tmp/SOPBench/logs/bank_fc.log`

---

## Next Step

Start the appleseed-flow practical-autoresearch loop with this baseline as R0.

Loop:
1. practical-autoresearch tunes appleseed-flow engine
2. appleseed-flow generates Bank SOP Flow
3. generated flow runs on SOPBench
4. bank score feeds back as the fitness function

Execution order for generated-flow evaluation:
1. `react`
2. `fc`

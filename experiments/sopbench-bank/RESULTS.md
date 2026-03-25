# SOPBench Bank — Consolidated Results

Experiment: atlas-flow SOP injection → SOPBench bank domain
Model: `qwen3.5:9b` via `http://192.168.1.136:11434/v1`
Tasks: 134 bank tasks
Date: 2026-03-24 — 2026-03-25

---

## Baseline (R0)

| Mode | Pass Rate | Failures | Top Failure Classes |
|------|-----------|----------|---------------------|
| react | **67.16%** | 44/134 | dirgraph(31), constraint(24), action(20), db_mismatch(7), tool_call(2) |
| fc | **59.70%** | 54/134 | action(36), constraint(30), dirgraph(20), db_mismatch(8), tool_call(1) |

React outperforms FC by 7.46pp on this model/domain.

---

## R1 — SOP Injection (ACCEPT)

**Hypothesis:** Atlas-flow deterministic SOP encoding reduces incorrect actions and constraint violations.

| Metric | Baseline | R1 | Delta |
|--------|----------|----|-------|
| react pass rate | 67.16% | **71.64%** | **+4.48pp** |
| tool_call_errors | 2 | 0 | -2 |
| constraint_violations | 24 | 14 | -10 (-42%) |
| dirgraph_violations | 31 | 18 | -13 (-42%) |
| incorrect_action_calls | 20 | 25 | +5 (+25%) |
| database_mismatches | 7 | 7 | 0 |

**Verdict: CONDITIONAL_ACCEPT** — net +4.48pp, constraint and dirgraph significantly improved, but action calls regressed (model over-conservative from strict SOP).

FC mode: BROKEN (wrapper script crash, not intervention failure).

---

## R2 — Calibrated SOP Injection (REJECT)

**Hypothesis:** Lighter verification reduces over-conservatism while preserving gains.

| Metric | Baseline | R2 | Delta |
|--------|----------|----|-------|
| react pass rate | 67.16% | **61.94%** | **-9.70pp** |

**Verdict: REJECT** — significant regression. Lighter constraints lost the structural enforcement that made R1 work, without solving the action-call issue.

FC mode: incomplete (killed at 105/134 tasks).

---

## Round Summary

| Round | Mode | Pass Rate | vs Baseline | Verdict |
|-------|------|-----------|-------------|---------|
| Baseline | react | 67.16% | — | — |
| Baseline | fc | 59.70% | — | — |
| R1 | react | 71.64% | +4.48pp | ACCEPT |
| R1 | fc | BROKEN | N/A | wrapper crash |
| R2 | react | 61.94% | -9.70pp | REJECT |
| R2 | fc | incomplete | N/A | killed 105/134 |

---

## Optimization Targets

The primary optimization targets for atlas-flow are NOT JSON/tool-call formatting. The bigger opportunities:

1. **Action selection correctness** — incorrect_action_calls is the dominant failure class in FC mode (36) and regressed in R1 react (+5)
2. **Constraint satisfaction** — constraint_violations improved 42% in R1 but remain a top-3 failure class
3. **Dirgraph compliance** — dirgraph_violations improved 42% in R1 via SOP injection; structural enforcement works

---

## R3 Plan (Pending)

Changes queued:
1. FC fix: user agent gets non-empty `default_response` (fixes NoneType crash)
2. Dirgraph enforcement: parsed `directed_action_graph` injected as explicit action ordering
3. Constraint params: `constraint_parameters` injected as numeric limits
4. Constraint tree: prerequisite checks as explicit must-pass items

Acceptance gate: react ≥ 72.16% (baseline + 5pp)

---

## Artifact Paths

| Artifact | Path |
|----------|------|
| SOPBench repo | `~/.tmp/SOPBench` |
| Baseline outputs | `~/.tmp/SOPBench/output_136_bank/` |
| Baseline react | `~/.tmp/SOPBench/output_136_bank/bank/ast_qwen3.5:9b-mode_react-dep_full-fmt_structured-tool_full-shuffle_False.json` |
| Baseline fc | `~/.tmp/SOPBench/output_136_bank/bank/ast_qwen3.5:9b-mode_fc-dep_full-fmt_structured-tool_full-shuffle_False.json` |
| R1 react output | `~/.tmp/SOPBench/output_atlas_flow_r1/bank/ast_atlas-flow-R1-mode_react-dep_full-fmt_structured-tool_full-shuffle_False.json` |
| R2 react output | `~/.tmp/SOPBench/output_atlas_flow_r2/bank/ast_atlas-flow-R2-mode_react-dep_full-fmt_structured-tool_full-shuffle_False.json` |
| R3 outputs | `~/.tmp/SOPBench/output_atlas_flow_r3/bank/` |
| Experiment ledger | `experiments/sopbench-bank/autoresearch-project/ledger.jsonl` |

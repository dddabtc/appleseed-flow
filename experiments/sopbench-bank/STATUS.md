# STATUS — Atlas Flow → SOPBench Pipeline

## 2026-03-25 — Autoresearch Rounds

### Baseline (裸跑 SOPBench, qwen3.5:9b, 134 tasks)

| Mode | Pass Rate | Failures | Top Failures |
|------|-----------|----------|--------------|
| react | **67.16%** | 44 | dirgraph(31) + constraint(24) + action(20) |
| fc | **59.70%** | 54 | action(36) + constraint(30) + dirgraph(20) |

### Round Results

| Round | Mode | Pass Rate | vs Baseline | Verdict |
|-------|------|-----------|-------------|---------|
| Baseline | react | 67.16% | — | — |
| Baseline | fc | 59.70% | — | — |
| R1 | react | 71.64% | +4.48pp | CONDITIONAL_ACCEPT |
| R1 | fc | BROKEN | N/A | FC wrapper crash |
| R2 | react | 61.94% | -9.70pp | REJECT (regression) |
| R2 | fc | incomplete | N/A | Killed at 105/134 |
| R3 | — | ready | — | FC fix + dirgraph + constraint injection |

### Optimization Target
NOT JSON formatting errors. Main opportunities:
1. action selection correctness
2. constraint satisfaction  
3. dirgraph / procedure-order compliance

### Autoresearch Integration (new)
- Entry point: `run_autoresearch.sh --baseline 0.6716 --mode react`
- Hypothesis selector: 12 hypotheses (prompt_suffix, few_shot, max_steps, strict_json, compact_history, combinations)
- Acceptance gate: smoke(5) → poc(20) → full(134) with 3-outcome gate
- Ledger: `ledger.jsonl` (resume support)
- Review: `REVIEW_AUTORESEARCH.md` (50% compliance, all P0-P2 issues fixed)

### Artifact Locations
- Baseline outputs: `/home/ubuntu/clawd/.tmp/SOPBench/output_136_bank/`
- R1 results: `autoresearch-project/R1_RESULTS.md`
- R2 results: `autoresearch-project/CURRENT_STATUS.md`
- Review: `REVIEW_AUTORESEARCH.md`
- Ledger: `autoresearch-project/ledger.jsonl`

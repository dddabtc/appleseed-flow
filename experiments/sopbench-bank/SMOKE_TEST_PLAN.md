# Smoke Test Plan: Autoresearch Loop End-to-End

**Date:** 2026-03-25
**Objective:** Verify the full autoresearch loop executes correctly with real LLM (136 Ollama qwen3.5:9b)
**LLM:** `http://192.168.1.136:11434` / `ollama/qwen3.5:9b`
**Scope:** 1 round only, coarse phase (5 tasks), verify every design component fires

## Pre-conditions

1. Ollama on 192.168.1.136:11434 is reachable and qwen3.5:9b is loaded
2. appleseed-flow venv is activated
3. Bank tasks JSON exists at `data/bank_tasks.json`
4. No stale ledger (use `--fresh` or clean ledger)

## Test Phases

### Phase 1: Infrastructure Check
- [ ] Ollama health: `curl http://192.168.1.136:11434/api/tags` returns qwen3.5:9b
- [ ] Import test: `python -c "from engine.autoresearch.run_autoresearch import main; print('OK')"`
- [ ] Bank tasks loaded: `python -c "from engine.sopbench import load_bank_tasks; t=load_bank_tasks('data/bank_tasks.json'); print(len(t), 'task groups')"`

### Phase 2: Single Round Execution (max-rounds=1)
Run:
```bash
cd /home/ubuntu/clawd/appleseed-flow
source .venv/bin/activate
python -m engine.autoresearch.run_autoresearch \
  --baseline 0.6716 \
  --mode react \
  --model qwen3.5:9b \
  --api-base http://192.168.1.136:11434 \
  --max-rounds 1 \
  --threshold 0.05 \
  --max-steps 10 \
  --max-cost-usd 5.0 \
  --fresh \
  --project-dir /home/ubuntu/clawd/appleseed-flow/experiments/sopbench-bank/smoke-test
```

### Phase 3: Verify All Design Components Fired

Check the ledger entry (`smoke-test/ledger.jsonl`) and stdout for:

| # | Component | What to Check | Pass Criteria |
|---|-----------|---------------|---------------|
| 1 | **LLM-guided hypothesis selection** | `hypothesis` field in ledger has `name`, `description`, `modifications`, `rationale` | Not just round-robin from seed catalog |
| 2 | **Coarse evaluation (5 tasks)** | `coarse_score` is a float 0.0-1.0 | Score is present and plausible |
| 3 | **Coarse phase analysis (LLM)** | `phase_analyses.coarse` has `has_signal`, `recommendation` | Not just fallback defaults |
| 4 | **Fine evaluation (20 tasks)** | `fine_score` present (if coarse passed gate) | Score present or documented skip |
| 5 | **Fine phase analysis (LLM)** | `phase_analyses.fine` present if fine ran | Has `viable_for_scale` |
| 6 | **Full evaluation (134 tasks)** | `full_score` present (if fine passed) | May not reach in 1-round smoke |
| 7 | **Telescope summary (LLM)** | `telescope_summary` has `signal_strength`, `primary_delta` | Not fallback |
| 8 | **Deep 5-question analysis (LLM)** | `deep_analysis` has all 5 `question_*` fields | All 5 answered |
| 9 | **SOTA scan (LLM)** | `sota_scan` has `competitive_now`, `scan_summary` | Not fallback |
| 10 | **Acceptance gate** | `verdict` is ACCEPT/REJECT/EXPLORE with `reason` | Decision present |
| 11 | **Cost tracking** | `cost_usd` > 0 and `llm_usage.total_tokens` > 0 | Tokens counted |
| 12 | **Failure classification** | `failure_distribution` has category counts | Categories present |
| 13 | **Ledger persistence** | `smoke-test/ledger.jsonl` has valid JSON entry | Parseable, all fields |
| 14 | **Summary/Report** | `autoresearch_summary.json` and `autoresearch_report.md` written | Files exist |

### Phase 4: Failure Mode Check

If any component falls back to defaults:
- Check if it's an LLM timeout/parse error → log it but don't fail the smoke test
- Check if it's a wiring error (wrong function signature, missing param) → **FAIL**

## Expected Duration

- Coarse (5 tasks): ~5 min
- Fine (20 tasks): ~20 min (if reached)
- Full (134 tasks): ~2 hrs (unlikely in 1-round smoke)

Realistic: 5-30 min depending on whether coarse passes the gate.

## Success Criteria

- **PASS**: All 14 components fire (even if some use fallback due to LLM parse issues)
- **CONDITIONAL PASS**: 12+ components fire, remaining have identified LLM issues
- **FAIL**: Import errors, wiring errors, crashes, or <10 components fire

# Current Status

**Last updated:** 2025-07-21
**Current round:** R1 (Baseline Measurement)
**Status:** ✅ Complete

## What happened
- Ran 60 baseline evals (20 flows × 3 runs) using prompt-only approach with qwen3.5:9b
- All metrics at 100%: FCR, OCR, SCR all perfect; SR and HSR both 0%
- Average response time: 63.4s, range 12.7s–135.3s
- No domain or flow-length effects observed (4–8 steps, 4 domains)

## Key findings
- qwen3.5:9b can follow step-by-step procedures perfectly when given explicit instructions
- This establishes a clean ceiling baseline: any R2 degradation is attributable to retrieval/memory, not instruction-following
- The `/no_think` prompt format works reliably
- Test suite may be too easy (simple, unambiguous flows) — future rounds should add adversarial cases

## Artifacts
- `research/results/r1_baseline_raw.jsonl` — 60 raw run results
- `research/results/r1_baseline_summary.md` — metrics tables
- `research/results/r1_analysis.md` — deep analysis and implications

## Next step
- **R2: Flow-from-Memory** — test whether the model can execute procedures retrieved from memory/context rather than given inline

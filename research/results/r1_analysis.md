# R1 Baseline Analysis: Prompt-Only Flow Compliance

## Executive Summary

qwen3.5:9b achieves **perfect flow compliance (100% FCR)** across all 60 runs (20 flows × 3 runs each) when given explicit step-by-step procedure prompts. This establishes a **ceiling baseline** — the model can follow procedures when told exactly what to do.

## Overall Metrics

| Metric | Value | Description |
|--------|-------|-------------|
| **FCR** | 100.0% | Flow Completion Rate — all steps done, correct order, no hallucinations |
| **OCR** | 100.0% | Order Compliance Rate — steps executed in correct sequence |
| **SCR** | 100.0% | Step Compliance Rate — fraction of expected steps executed |
| **SR** | 0.0% | Skip Rate — no steps were skipped |
| **HSR** | 0.0% | Hallucinated Step Rate — no phantom steps added |

## Per-Domain Breakdown

All 4 domains scored identically (100% across all metrics):
- **content_publishing** (5 flows, 15 runs)
- **customer_service** (5 flows, 15 runs)
- **data_processing** (5 flows, 15 runs)
- **devops** (5 flows, 15 runs)

## Per-Flow-Length Breakdown

| Steps | Runs | FCR | Notes |
|-------|------|-----|-------|
| 4 | 6 | 100% | Shortest flows (tweet-workflow, setup-monitoring) |
| 5 | 21 | 100% | Most common length |
| 6 | 15 | 100% | — |
| 7 | 12 | 100% | — |
| 8 | 6 | 100% | Longest flows (blog-post-publish, deploy-service) |

No correlation between flow length (4–8 steps) and compliance. The model handles all lengths equally well.

## Timing Analysis

- **Average response time:** 63.4s
- **Range:** 12.7s (backup-restore run 1) to 135.3s (data-validation-chain run 1)
- **Average response length:** 2245 chars
- Longer flows tend to have longer response times (expected)

## Failure Mode Analysis

**No failures observed.** Zero skipped steps, zero order violations, zero hallucinated steps across all 60 runs.

## Interpretation & Implications for R2

### What R1 tells us
1. **qwen3.5:9b can follow procedures perfectly** when given a complete, explicit procedure listing
2. The prompt format (numbered steps with IDs and actions) is well-understood by the model
3. The `/no_think` prefix successfully suppresses chain-of-thought overhead
4. No domain or flow-length effects — the model is robust across our test suite

### What R1 does NOT tell us
1. Whether the model can **recall** these procedures from memory/context (R2 will test this)
2. Whether the model can handle **ambiguous or partial** procedure triggers
3. Whether the model can **adapt** procedures to novel situations
4. Whether compliance degrades with **much longer** flows (>10 steps)

### Implications for experimental design
- The 100% baseline means any drop in R2 (flow-from-memory) is attributable to the retrieval/memory mechanism, not the model's instruction-following ability
- This is the **ideal outcome** for a baseline — it cleanly separates "can the model follow instructions" from "can the model remember/retrieve instructions"
- Future experiments should include adversarial flows (conflicting steps, ambiguous triggers) to find the model's actual limits

## Statistical Notes

- **Sample size:** 60 runs (20 flows × 3 runs each)
- **Variance:** 0 across all metrics (perfect scores on every run)
- **Confidence:** Very high that the true FCR is near 100% for this task format, but the test suite is relatively simple (4–8 steps, clear action descriptions, no ambiguity)
- **Limitation:** The evaluation parser uses keyword matching (step IDs in response text), which may be overly generous. A stricter evaluation checking exact output format could yield different results. However, manual spot-checks of responses confirm genuine step execution, not just keyword mentions.

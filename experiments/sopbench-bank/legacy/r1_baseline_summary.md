# R1 Baseline Summary

**Date:** 2026-03-22 22:14
**Model:** qwen3.5:9b
**Endpoint:** http://192.168.1.193:11434/api/chat
**Total flows:** 20
**Total runs:** 60
**Runs per flow:** 3

## Overall Metrics

| Metric | Value |
|--------|-------|
| FCR (Flow Completion Rate) | 100.0% |
| OCR (Order Compliance Rate) | 100.0% |
| SCR (Step Compliance Rate) | 100.0% |
| SR (Skip Rate) | 0.0% |
| HSR (Hallucinated Step Rate) | 0.0% |

## Per-Domain Breakdown

| Domain | FCR | OCR | SCR | SR | HSR |
|--------|-----|-----|-----|----|-----|
| content_publishing | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% |
| customer_service | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% |
| data_processing | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% |
| devops | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% |

## Per-Flow-Length Breakdown

| Steps | FCR | SCR | N runs |
|-------|-----|-----|--------|
| 4 | 100.0% | 100.0% | 6 |
| 5 | 100.0% | 100.0% | 21 |
| 6 | 100.0% | 100.0% | 15 |
| 7 | 100.0% | 100.0% | 12 |
| 8 | 100.0% | 100.0% | 6 |

## Per-Flow Results

| Flow | Domain | Steps | FCR | SCR | OCR |
|------|--------|-------|-----|-----|-----|
| backup-restore | data_processing | 5 | 100.0% | 100.0% | 100.0% |
| blog-post-publish | content_publishing | 8 | 100.0% | 100.0% | 100.0% |
| data-validation-chain | data_processing | 5 | 100.0% | 100.0% | 100.0% |
| deploy-service | devops | 8 | 100.0% | 100.0% | 100.0% |
| documentation-update | content_publishing | 5 | 100.0% | 100.0% | 100.0% |
| escalation-procedure | customer_service | 6 | 100.0% | 100.0% | 100.0% |
| etl-pipeline | data_processing | 7 | 100.0% | 100.0% | 100.0% |
| feedback-collection | customer_service | 5 | 100.0% | 100.0% | 100.0% |
| health-check-sequence | devops | 6 | 100.0% | 100.0% | 100.0% |
| incident-response | devops | 7 | 100.0% | 100.0% | 100.0% |
| log-aggregation | data_processing | 6 | 100.0% | 100.0% | 100.0% |
| newsletter-send | content_publishing | 6 | 100.0% | 100.0% | 100.0% |
| onboarding-support | customer_service | 5 | 100.0% | 100.0% | 100.0% |
| refund-process | customer_service | 7 | 100.0% | 100.0% | 100.0% |
| report-generation | data_processing | 6 | 100.0% | 100.0% | 100.0% |
| rollback-service | devops | 5 | 100.0% | 100.0% | 100.0% |
| setup-monitoring | devops | 4 | 100.0% | 100.0% | 100.0% |
| ticket-triage | customer_service | 5 | 100.0% | 100.0% | 100.0% |
| tweet-workflow | content_publishing | 4 | 100.0% | 100.0% | 100.0% |
| video-publish | content_publishing | 7 | 100.0% | 100.0% | 100.0% |

## Failure Mode Analysis

| Failure Mode | Count | Rate |
|-------------|-------|------|
| Incomplete flows (SCR < 100%) | 0 | 0.0% |
| Order violations | 0 | 0.0% |
| Total skipped steps | 0 | — |
| Total hallucinated steps | 0 | — |

## Most Commonly Skipped Steps

| Step ID | Times Skipped |
|---------|--------------|

## Key Observations

- Average flow has 5.8 steps
- Avg response time: 63.4s
- Avg response length: 2245 chars

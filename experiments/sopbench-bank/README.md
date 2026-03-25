# atlas-flow-sopbench-bank

Minimal practical-autoresearch-style scaffold for running SOPBench bank-domain experiments with atlas-flow semantics.

## Purpose

This is a stopgap execution scaffold because the current local `atlas-flow` repo is still a research/design repo, not a complete runnable engine.

The scaffold does three things:

1. Define a bank-domain benchmark run as a deterministic flow
2. Separate deterministic control from model generation
3. Record durable artifacts/logs/results for later iteration

## Target setup

- Benchmark: SOPBench
- Domain: `bank`
- Model host: `http://192.168.1.136:11434/v1`
- Model: `qwen3.5:9b`
- Modes: `react`, `fc`

## Files

- `flow.yaml` — atlas-flow-style flow definition
- `DESIGN.md` — execution semantics and why this exists
- `STATUS.md` — progress/status notes for this run family

## Honest boundary

This is not proof that atlas-flow already has a production engine.
It is a minimal executable scaffold designed in atlas-flow style so we can test the intervention honestly.

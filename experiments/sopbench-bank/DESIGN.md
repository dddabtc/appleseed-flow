# DESIGN

## Goal

Test whether appleseed-flow-style deterministic control can improve SOPBench bank-domain execution quality versus raw SOPBench modes.

## Why a scaffold instead of using appleseed-flow directly

The current local `~/.tmp/appleseed-flow` repository contains:
- design docs
- research program
- baseline eval artifacts

It does **not** currently expose a complete local runner/compiler/codegen stack that can honestly be used as a ready-made execution engine for this benchmark.

So this scaffold serves as a minimal intervention layer.

## Intervention hypothesis

Raw SOPBench `react` mode currently lets the model generate tool calls directly.
Observed failure already seen in current run:
- malformed JSON tool arguments
- `JSONDecodeError` in SOPBench ReAct path

appleseed-flow-style intervention should help mainly by:
1. making control flow explicit
2. reducing freedom in action formatting
3. externalizing retries/checkpoints/logging

It will **not** magically fix:
- wrong business reasoning
- wrong parameter extraction
- misunderstanding of task intent

## Minimal flow semantics

1. prepare benchmark config
2. run baseline mode (`react` or `fc`)
3. checkpoint artifact path
4. inspect errors/failure signatures
5. optionally run intervention mode
6. collect/evaluate results
7. write summary

## Durable artifacts

- logs
- output json
- status summary
- notes on failure classes

## Acceptance

This scaffold is useful if it produces:
- reproducible runs
- durable artifacts
- clearer attribution of failures
- a clean place to insert formatting-control interventions

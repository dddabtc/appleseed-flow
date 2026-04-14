# Appleseed Flow × Practical Autoresearch × SOPBench Bank

## Canonical Loop Definition

This is the correct full loop for this project.
Do not collapse it into a direct one-off SOPBench run.

```text
Autoresearch Loop
 └─ tunes Appleseed Flow Engine
 └─ which generates Bank SOP Flow
 └─ which runs against SOPBench
 └─ score feeds back to autoresearch
```

## Optimization Target

The object being optimized is **Appleseed Flow Engine** itself.

Not the immediate goal:
- not “just run SOPBench bank directly”
- not “manually improve one bank task”
- not “patch one output format issue and stop”

The real goal:
- improve Appleseed Flow so that each round it can generate a better Bank SOP Flow
- run that flow against SOPBench bank
- use the resulting bank score as the fitness signal for the next round

## Round Structure

Each round should follow this pattern:

1. Analyze failures from prior SOPBench bank run
2. Improve Appleseed Flow Engine / compiler / flow semantics
3. Regenerate Bank SOP Flow
4. Re-run against SOPBench bank
5. Collect score and failure breakdown
6. Feed score + failure analysis back into autoresearch

### Required mode order

For both the direct baseline and the appleseed-flow-generated Bank SOP Flow, the execution order is fixed:

1. `react`
2. `fc`

Do not run `fc` before `react`.
Do not skip `react`.
Do not compare appleseed-flow vs baseline using mismatched mode order.

## Fitness Function

Primary fitness signal:
- **SOPBench bank score**

Secondary diagnostics:
- failure class breakdown
- tool-call formatting failures
- ordering / dirgraph violations
- constraint violations
- wrong action selection
- latency / retry / resumability behavior

## Architectural Roles

- **Outer loop**: practical-autoresearch methodology
- **Optimized system**: appleseed-flow engine
- **Generated artifact per round**: Bank SOP Flow
- **Evaluation environment**: SOPBench bank domain
- **Reward / fitness**: bank-domain score

## Important Constraint

Direct SOPBench runs may be used only as:
- baseline measurement
- failure capture
- sanity check

They are **not** the main loop.

The main loop must be:
- autoresearch tunes appleseed-flow
- appleseed-flow generates flow
- generated flow is evaluated on SOPBench
- score feeds back into autoresearch

## Short Version

If there is any ambiguity later, use this interpretation:

> We are building a self-improving system where practical-autoresearch optimizes Appleseed Flow Engine by using SOPBench bank score as the engine's fitness function.

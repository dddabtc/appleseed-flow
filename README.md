# Atlas Flow

Step-level flow execution engine for AI agents — making LLMs follow fixed procedures reliably.

## Problem

LLMs are probabilistic. Procedures are deterministic. When you need an AI agent to follow a fixed sequence of steps (SOP, workflow, pipeline), current approaches either:

- **Prompt-only**: unreliable — skips steps, wrong order, hallucinated steps
- **Hard-coded DAG**: reliable but inflexible — new workflow = new code

Atlas Flow sits in between: **define flows declaratively, execute them deterministically, let LLMs handle each step's intelligence.**

## Status

🚧 Early development — architecture phase

## Part of Atlas

Atlas Flow is the flow execution subsystem of [Atlas](https://github.com/dddabtc/atlas) — Unified Agent System.

| Subsystem | Repo | Role |
|-----------|------|------|
| Memory | [atlas-memory](https://github.com/dddabtc/atlas-memory-releases) | Long-term memory |
| Flow | **atlas-flow** (this repo) | Step-level flow execution |
| Orchestrator | [atlas-orchestrator](https://github.com/dddabtc/atlas-orchestrator) | Multi-agent coordination |
| Roundtable | [atlas-roundtable](https://github.com/dddabtc/atlas-roundtable) | Adversarial decision |
| Evolution | [atlas-evolution](https://github.com/dddabtc/atlas-evolution) | Self-improvement |

## License

MIT

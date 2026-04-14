# Appleseed Flow Engine — Original Requirements

> Author: Howard (dddabtc)
> Date: 2026-03-23

## The Pipeline

a. **Human**: Say a clause and goal, or draw a chart

b. **Engine-AI**: Rewrite this to a fixed YAML flow description by LLM using:
   - Knowledge graph
   - Memory
   - Communication with human and ask for more detail
   - Fixed flow step in YAML
   - Saved flow templates (env preparation, monitoring and reporting system, hook and check at every in and out against the LLM, log monitoring and inspection, doom loop breaking by using tools hook, etc.)
   - Inferences

c. **Engine-AI**: Write hard codes (Python or TypeScript) according to the YAML flow generated

d. **Engine-AI**: Do a smoke and POC test on this flow, then generate the CI. Make sure this flow is totally right.

> There must be a version management system like Git during stages a–d.

e. **Engine-AI**: Execute the coded flow, can resume against unexpected stop and monitored during the whole procedure

## Principles

- Keep simple and use mature tools
- Do not develop wheels (don't reinvent the wheel)
- Self-contained

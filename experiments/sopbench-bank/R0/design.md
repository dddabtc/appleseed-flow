# R0 design

Implemented four pass-through hook points inside engine/steps/agent_loop.py plus trace.jsonl emission keyed by task id. The goal was to observe control flow without altering task semantics.

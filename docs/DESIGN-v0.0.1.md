# Appleseed Flow — Design Document

## Overview

Appleseed Flow is a lightweight, LLM-agnostic execution engine that enforces step-level compliance for multi-step procedures (SOPs, workflows, pipelines). The core insight: **separate deterministic flow control from non-deterministic LLM execution**.

## Core Abstractions

### Flow
A declarative definition of a multi-step procedure.
- Defined in YAML
- Contains ordered steps with metadata
- Immutable once loaded (versioned)

### Step
A single unit of work within a flow.
- Has: id, name, description, input schema, output schema, type
- Types: `llm` (LLM executes), `tool` (function call), `human` (human input), `gate` (validation check)
- Each step is independently executable

### Execution
A single run of a flow.
- Tracks: current step, step history, state, status
- States: `pending`, `running`, `completed`, `failed`, `paused`
- Persisted to disk/DB for durability

### State
The accumulated context flowing through an execution.
- Key-value store
- Each step reads from and writes to state
- Schema-validated at step boundaries

## Flow Definition Format (YAML)

```yaml
flow:
  id: customer-support-escalation
  version: "1.0"
  description: "Handle customer support escalation"
  
  inputs:
    ticket_id: { type: string, required: true }
    customer_message: { type: string, required: true }
  
  steps:
    - id: classify
      name: "Classify Issue"
      type: llm
      prompt_template: |
        Classify the following customer issue into one of: billing, technical, account, other.
        Customer message: {{customer_message}}
      output:
        category: { type: string, enum: [billing, technical, account, other] }
    
    - id: lookup_history
      name: "Lookup Customer History"
      type: tool
      tool: customer_history_lookup
      input:
        ticket_id: "{{ticket_id}}"
      output:
        history: { type: array }
    
    - id: draft_response
      name: "Draft Response"
      type: llm
      prompt_template: |
        Draft a response for this {{category}} issue.
        Customer message: {{customer_message}}
        Customer history: {{history}}
      output:
        draft: { type: string }
    
    - id: review_gate
      name: "Quality Check"
      type: gate
      condition: "len(draft) > 50 and category in ['billing', 'technical', 'account', 'other']"
      on_fail: retry_step(draft_response, max=2)
    
    - id: send_response
      name: "Send Response"
      type: tool
      tool: send_customer_response
      input:
        ticket_id: "{{ticket_id}}"
        response: "{{draft}}"

  on_error:
    default: pause_and_notify
    max_retries: 3
```

## Execution Model

```
┌─────────────────────────────────────────┐
│              Flow Engine                │
│                                         │
│  ┌──────────┐    ┌──────────────────┐  │
│  │ YAML     │───▶│ Flow Definition  │  │
│  │ Parser   │    │ (immutable)      │  │
│  └──────────┘    └──────────────────┘  │
│                          │              │
│                          ▼              │
│  ┌──────────────────────────────────┐  │
│  │        State Machine             │  │
│  │                                  │  │
│  │  current_step ──▶ execute ──▶    │  │
│  │       ▲          validate        │  │
│  │       │              │           │  │
│  │       └── advance ◀──┘           │  │
│  └──────────────────────────────────┘  │
│         │              │                │
│         ▼              ▼                │
│  ┌──────────┐   ┌──────────────┐       │
│  │ LLM      │   │ Tool         │       │
│  │ Adapter  │   │ Registry     │       │
│  └──────────┘   └──────────────┘       │
└─────────────────────────────────────────┘
```

### Execution Loop

1. **Load** flow definition from YAML
2. **Initialize** execution state (or resume from checkpoint)
3. **For each step:**
   a. Read current step definition
   b. Prepare input from state (template rendering)
   c. Execute step (LLM call / tool call / human wait / gate check)
   d. Validate output against schema
   e. Write output to state
   f. Checkpoint state to persistence
   g. Advance to next step
4. **Complete** or **fail** with full execution record

### Key Design Decisions

1. **One LLM call per step** — prevents the model from "running ahead" or skipping
2. **State checkpoint after every step** — enables resume after crash
3. **Output validation before advance** — catches errors early
4. **Minimal context per step** — only current step description + relevant prior outputs, not full history

## State Persistence

Two tiers:
- **File-based** (default): JSON file per execution, suitable for development and single-machine use
- **Database** (optional): SQLite or PostgreSQL for production, multi-execution queries

```
executions/
  {execution_id}/
    state.json        # Current state
    history.jsonl     # Step-by-step log
    flow.yaml         # Snapshot of flow definition used
```

## Error Handling / Retry

- **Step-level retry**: configurable per step (max_retries, backoff)
- **Validation failure**: retry the step with error feedback in prompt
- **LLM failure**: retry with exponential backoff
- **Unrecoverable error**: pause execution, notify, allow manual intervention
- **Flow-level timeout**: configurable overall timeout

## LLM-Agnostic Design

```python
class LLMAdapter(Protocol):
    async def complete(self, prompt: str, **kwargs) -> str: ...

# Implementations
class OpenAIAdapter(LLMAdapter): ...
class AnthropicAdapter(LLMAdapter): ...
class LocalModelAdapter(LLMAdapter): ...
```

The engine never calls an LLM directly — always through the adapter interface.

## Integration with Appleseed

- **appleseed-orchestrator**: Orchestrator can invoke flows as high-level actions. A "run flow X" becomes a managed execution.
- **appleseed-memory**: Flow execution history can be stored in appleseed-memory for cross-session recall.
- **appleseed-roundtable**: Complex decision steps can delegate to roundtable for multi-perspective analysis.

## Metrics Collection

Every execution automatically tracks:
- Step completion timestamps
- Step success/failure/retry counts
- Output validation pass/fail
- Total execution time
- LLM token usage per step

These feed directly into the FCR/SCR/OCR/SR/HSR metrics defined in the research program.

## Non-Goals (v1)
- Visual flow editor
- Real-time streaming within steps
- Multi-flow orchestration (that's appleseed-orchestrator's job)
- Dynamic flow modification during execution

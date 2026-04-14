# Appleseed Flow Engine — Design Document v0.1

> **Status:** Draft  
> **Author:** dda  
> **Last Updated:** 2026-03-23

---

## 0. Executive Summary

The Appleseed Flow Engine is a compiler pipeline that transforms human intent into executable, monitored, resumable agent workflows. The core insight is to treat workflow creation as a multi-pass compilation problem:

```
Human Intent → Structured YAML → Deterministic Code → Validated CI → Monitored Execution
```

Every stage increases concreteness and decreases ambiguity. The LLM's creative role is concentrated in the early stages and deliberately excluded from later ones. Git provides versioning across the entire pipeline. The system is self-contained, builds on mature tooling, and invents nothing that already exists.

---

## 1. Design Principles

| Principle | Implication |
|---|---|
| **Compiler, not chatbot** | Each stage has a defined input/output contract. No stage "hopes" the next one works. |
| **LLM boundary discipline** | LLM is heavily involved in Stage A→B, minimally in B→C, absent from D→E. |
| **No wheel reinvention** | Git for versioning. Pytest for testing. Jinja2 for codegen. Structured JSON logs for monitoring. |
| **Self-contained** | Single deployable unit. No mandatory external orchestration services (Temporal, Airflow, etc.). |
| **Fail loud, resume cheap** | Every step checkpoints. Every failure is logged with full context. Resume is a first-class operation. |
| **The YAML is the contract** | The YAML DSL schema is the single source of truth that decouples intent-understanding from code-execution. |

---

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Appleseed Flow Engine                            │
│                                                                     │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐      │
│  │ Stage A  │───▶│ Stage B  │───▶│ Stage C  │───▶│ Stage D  │      │
│  │ Intent   │    │ Compile  │    │ CodeGen  │    │ Validate │      │
│  │ Capture  │    │ to YAML  │    │          │    │          │      │
│  └──────────┘    └──────────┘    └──────────┘    └──────────┘      │
│       │               │               │               │             │
│       ▼               ▼               ▼               ▼             │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                    Git Version Control                      │    │
│  │  intent.md → flow.yaml → flow_exec.py → tests/ + ci.yaml  │    │
│  └─────────────────────────────────────────────────────────────┘    │
│                                                       │             │
│                                                       ▼             │
│                                                ┌──────────┐        │
│                                                │ Stage E  │        │
│                                                │ Execute  │        │
│                                                │ + Monitor│        │
│                                                └──────────┘        │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    Shared Infrastructure                      │   │
│  │  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌───────────┐ │   │
│  │  │ Knowledge  │ │   Appleseed    │ │  Template  │ │  Hook     │ │   │
│  │  │ Graph      │ │   Memory   │ │  Library   │ │  Registry │ │   │
│  │  └────────────┘ └────────────┘ └────────────┘ └───────────┘ │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. The YAML DSL Schema (The Linchpin)

The YAML schema is the contract between "understanding what to do" and "doing it." It must be strict enough for deterministic codegen, yet expressive enough to capture real workflows.

### 3.1 Schema Definition

```yaml
# ─── Flow Metadata ───────────────────────────────────────────
flow:
  id: string                    # unique identifier
  version: semver               # e.g. "0.1.0"
  name: string                  # human-readable name
  description: string           # what this flow does
  created_from: string          # git ref of intent.md
  tags: [string]                # for template library indexing

# ─── Global Configuration ────────────────────────────────────
config:
  timeout_seconds: int          # max total flow duration
  max_step_retries: int         # default retry count per step
  checkpoint_strategy: enum     # after_each_step | on_branch | manual
  log_level: enum               # debug | info | warn | error
  doom_loop:
    max_iterations: int         # hard cap on any loop construct
    max_llm_calls: int          # hard cap on total LLM invocations
    similarity_threshold: float # detect repeated outputs (0.0-1.0)

# ─── Variables ────────────────────────────────────────────────
variables:
  - name: string
    type: string | int | float | bool | json | list
    default: any                # optional
    source: input | env | step_output | literal

# ─── Steps ────────────────────────────────────────────────────
steps:
  - id: string                  # unique within flow
    name: string                # human-readable
    type: enum                  # see §3.2 Step Types

    # ── Input/Output Contract ──
    input:
      schema: json_schema       # what this step expects
      source: mapping           # {param: "step_x.output.field"}
    output:
      schema: json_schema       # what this step produces

    # ── Control Flow ──
    next: string | null         # next step id (null = end)
    on_error: string | null     # step id on failure (null = fail flow)

    # ── Hooks (§3.3) ──
    hooks:
      pre:  [hook_ref]
      post: [hook_ref]

    # ── Retry & Timeout ──
    retry:
      max_attempts: int
      backoff: constant | linear | exponential
      delay_seconds: int
    timeout_seconds: int

    # ── Type-specific config (§3.2) ──
    config: object

# ─── Edges (explicit when graph is non-linear) ───────────────
edges:
  - from: step_id
    to: step_id
    condition: expression | null  # null = unconditional
```

### 3.2 Step Types (Finite Set)

Every step in the flow must be one of these types. No freeform step types are allowed.

| Type | Purpose | Config Fields |
|---|---|---|
| `llm_call` | Invoke an LLM with a prompt template | `model`, `prompt_template`, `temperature`, `max_tokens`, `response_format` |
| `tool_call` | Invoke a registered external tool or API | `tool_id`, `tool_params`, `auth_ref` |
| `human_gate` | Pause and wait for human input/approval | `prompt`, `timeout_seconds`, `auto_approve_condition` |
| `branch` | Conditional routing | `condition`, `true_branch`, `false_branch` |
| `loop` | Repeat a sub-sequence | `over`, `body_steps`, `exit_condition`, `max_iterations` |
| `parallel` | Execute steps concurrently | `branches: [step_id]`, `join_strategy: all | any | n_of_m` |
| `checkpoint` | Explicit state save point | `label`, `metadata` |
| `transform` | Pure data transformation (no side effects) | `expression`, `language: jinja2 | jsonpath | python_expr` |
| `subflow` | Invoke another saved flow by reference | `flow_ref`, `version`, `input_mapping` |
| `noop` | Placeholder / documentation node | `comment` |

**Design rationale:** This set covers the control flow primitives needed for any agent workflow. `subflow` enables composition without complexity. `transform` keeps data plumbing explicit. The absence of a generic "code" step is intentional — if you need arbitrary code, it belongs in a `tool_call` with a registered tool.

### 3.3 Hook System

Hooks are the immune system of the flow. They run at step boundaries and enforce invariants.

```yaml
hooks:
  registry:
    - id: validate_schema
      type: builtin
      description: "Validate step I/O against declared schema"

    - id: log_io
      type: builtin
      description: "Log step input/output to structured log"

    - id: doom_loop_check
      type: builtin
      description: "Compare LLM output to previous N outputs for similarity"

    - id: token_budget_check
      type: builtin
      description: "Enforce cumulative token budget"

    - id: human_review
      type: gate
      description: "Require human approval before proceeding"

    - id: output_guardrail
      type: llm_judge
      description: "Run a lightweight LLM check on output quality/safety"
      config:
        judge_model: "fast-model"
        criteria: "relevance, safety, schema_compliance"

    - id: custom_validator
      type: tool_call
      description: "Call an external validation service"
      config:
        tool_id: "my_validator"
```

**Builtin hooks** are provided by the engine (no code generation needed). **Custom hooks** are just `tool_call` or `llm_judge` steps that run in hook position.

---

## 4. Stage A — Intent Capture

### 4.1 Purpose

Capture the human's goal in whatever form they provide: natural language, a diagram, a bullet list, or a reference to a prior flow.

### 4.2 Mechanism

```
Input:  Human utterance (text, image, file)
Output: intent.md — a structured intent document committed to Git
```

The engine does minimal processing here. It records:
- The raw human input
- Timestamp and context metadata
- A reference to any prior flows or templates the human mentioned

### 4.3 What Stage A Does NOT Do

Stage A does not try to understand or decompose the intent. That is Stage B's job. The separation exists so the raw intent is always preserved as an immutable record.

---

## 5. Stage B — Intent → YAML Compilation

### 5.1 Purpose

Transform ambiguous human intent into a strict YAML flow definition conforming to the DSL schema (§3).

### 5.2 Information Sources

```
┌────────────────────────────────────────────────────────┐
│                   Stage B: Compiler                    │
│                                                        │
│   ┌──────────┐   ┌──────────┐   ┌──────────────────┐  │
│   │ Knowledge │   │  Appleseed   │   │ Template Library │  │
│   │ Graph     │   │  Memory  │   │ (saved flows)    │  │
│   └────┬─────┘   └────┬─────┘   └────────┬─────────┘  │
│        │              │                   │            │
│        ▼              ▼                   ▼            │
│   ┌────────────────────────────────────────────┐       │
│   │          LLM Compilation Pass              │       │
│   │                                            │       │
│   │  1. Parse intent                           │       │
│   │  2. Match against templates                │       │
│   │  3. Identify unknowns → ask human          │       │
│   │  4. Generate YAML draft                    │       │
│   │  5. Self-validate against DSL schema       │       │
│   │  6. Iterate until schema-valid             │       │
│   └────────────────────────────────────────────┘       │
│        │              │                                │
│        ▼              ▼                                │
│   ┌──────────┐  ┌───────────┐                          │
│   │ flow.yaml│  │ Human Q&A │ ◀──── clarification loop │
│   └──────────┘  └───────────┘                          │
└────────────────────────────────────────────────────────┘
```

### 5.3 The Six Resources

**1. Knowledge Graph** — Contains domain knowledge: what tools are available, what APIs exist, what constraints apply (rate limits, auth requirements, data formats). The LLM queries this to ground its flow design in reality rather than hallucination.

**2. Appleseed Memory** — Past flows, user preferences, known failure patterns, common parameter values. If the user built a similar flow before, memory surfaces the relevant context.

**3. Human Clarification Loop** — When the LLM identifies ambiguity it cannot resolve from KG or Memory, it asks the human. This is a structured Q&A, not freeform chat. The engine tracks which questions have been asked and answered.

**4. YAML DSL Schema** — The target format. The LLM is prompted with the full schema definition and must produce conforming output. Schema validation runs after generation; failures trigger a self-correction loop (max 3 iterations, then escalate to human).

**5. Template Library** — Pre-built flow patterns for common concerns:

| Template | Contains |
|---|---|
| `env_preparation` | Dependency checks, credential validation, workspace setup |
| `monitoring_harness` | Structured log emission, metrics collection, alert rules |
| `hook_suite_standard` | Schema validation, doom loop detection, token budget, I/O logging |
| `human_gate_pattern` | Approval workflow with timeout and escalation |
| `retry_with_fallback` | Exponential backoff → alternative strategy → human escalation |
| `checkpoint_resume` | State serialization and recovery pattern |

Templates are composable. A generated flow can `include` multiple templates. Templates are themselves versioned YAML.

**6. Inferences** — LLM reasoning to fill gaps between what the human said, what the knowledge graph knows, and what the templates provide. This is the "creative" part of Stage B.

### 5.4 Clarification Protocol

The clarification loop follows a strict protocol:

```yaml
clarification:
  max_rounds: 5
  question_format:
    - what: "What is unknown"
      why: "Why the engine needs to know"
      options: ["Suggested answers if applicable"]
      default: "What happens if human doesn't answer"
  escalation: "After max_rounds, generate best-effort YAML + flag uncertainties"
```

### 5.5 Output

A schema-valid `flow.yaml` committed to Git, plus a `compilation_notes.md` documenting:
- Which templates were applied
- Which questions were asked and how they were answered
- Which inferences were made (and their confidence)
- Known limitations or assumptions

---

## 6. Stage C — YAML → Code Generation

### 6.1 Purpose

Generate deterministic, executable code from the YAML flow definition.

### 6.2 Core Design Decision: Template Engine, Not LLM

```
flow.yaml  ──▶  Jinja2 Template Engine  ──▶  flow_exec.py
                       │
                       ▼
              Code Templates (per step type)
              ├── llm_call.py.j2
              ├── tool_call.py.j2
              ├── branch.py.j2
              ├── loop.py.j2
              ├── parallel.py.j2
              ├── human_gate.py.j2
              ├── checkpoint.py.j2
              ├── transform.py.j2
              ├── subflow.py.j2
              └── runner.py.j2
```

**Why not LLM?** Because the YAML schema is strict enough that each step type maps to a known code pattern. Using an LLM here introduces non-determinism at a stage where non-determinism is a bug, not a feature.

**When LLM is allowed:** If a step contains a `prompt_template` field (for `llm_call` steps), the template text is embedded verbatim into the generated code. The LLM authored the prompt in Stage B; Stage C just places it.

### 6.3 Target Language: Python

Rationale:
- Deepest agent/ML tooling ecosystem
- Simplest execution environment
- Best library coverage for LLM clients, HTTP, data processing
- No compilation step needed

### 6.4 Generated Code Structure

```
flow_exec/
├── __init__.py
├── main.py              # entry point: parse args, load state, run
├── steps/
│   ├── step_1.py        # one file per step
│   ├── step_2.py
│   └── ...
├── hooks/
│   ├── builtins.py      # schema validation, logging, doom loop
│   └── custom.py        # any custom hooks
├── state.py             # checkpoint save/load (SQLite)
├── config.py            # parsed flow config + env vars
├── requirements.txt     # pinned dependencies
└── flow.yaml            # embedded copy of source YAML
```

Each `step_X.py` follows an identical interface:

```python
# step_1.py — generated code, do not edit
import json
from state import load_checkpoint, save_checkpoint
from hooks.builtins import run_pre_hooks, run_post_hooks

STEP_ID = "step_1"
STEP_TYPE = "llm_call"

INPUT_SCHEMA = { ... }   # from YAML
OUTPUT_SCHEMA = { ... }   # from YAML

def execute(context):
    """
    Args:
        context: dict with 'variables', 'step_outputs', 'config'
    Returns:
        dict conforming to OUTPUT_SCHEMA
    """
    run_pre_hooks(STEP_ID, context)

    # --- type-specific logic (from template) ---
    result = _do_llm_call(context)
    # --- end type-specific logic ---

    run_post_hooks(STEP_ID, context, result)
    save_checkpoint(STEP_ID, context, result)
    return result
```

### 6.5 LLM Fallback for Edge Cases

If a step's config contains fields that cannot be resolved by templates alone (rare), the codegen falls back to a constrained LLM call with:
- The YAML step definition as input
- The code template as skeleton
- Strict instruction: fill only the `# --- type-specific logic ---` section
- Output validated against the step's interface contract

This fallback is logged and flagged for human review in Stage D.

---

## 7. Stage D — Validation & CI

### 7.1 Purpose

Prove the generated flow is correct before execution. Generate CI pipeline for ongoing validation.

### 7.2 Validation Layers

```
Layer 1: Static Analysis (no execution)
├── YAML schema conformance
├── Step graph reachability (no orphan steps)
├── Cycle detection in non-loop paths
├── Variable reference resolution (no undefined vars)
├── Hook reference resolution (all hooks exist)
└── Doom loop static analysis (loops have bounded max_iterations)

Layer 2: Dry Run (mock execution)
├── Execute flow with mock inputs
├── Verify each step produces schema-valid output
├── Verify branch conditions are evaluable
├── Verify all tool_call references resolve
└── Measure: estimated token usage, estimated latency

Layer 3: Smoke Test (real execution, safe inputs)
├── Run with minimal real inputs
├── Verify end-to-end completion
├── Verify checkpoint/resume cycle
└── Verify monitoring output format

Layer 4: POC Test (representative inputs)
├── Run with representative real-world inputs
├── Verify output quality (LLM judge or human)
├── Performance profiling
└── Cost estimation
```

### 7.3 CI Generation

Output: a CI configuration file for the project's chosen CI system.

```yaml
# .github/workflows/flow-ci.yml (generated)
name: Flow Validation
on:
  push:
    paths: ['flow.yaml', 'flow_exec/**']
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.11' }
      - run: pip install -r flow_exec/requirements.txt
      - run: python -m pytest tests/test_schema.py       # Layer 1
      - run: python -m pytest tests/test_dry_run.py       # Layer 2
      - run: python -m pytest tests/test_smoke.py         # Layer 3
```

### 7.4 Gating

Stage D produces a validation report. The flow cannot proceed to Stage E unless:
- Layer 1 and 2: all pass (automated gate)
- Layer 3: all pass (automated gate)
- Layer 4: human approval (if flow involves real external effects)

---

## 8. Stage E — Execution & Monitoring

### 8.1 Purpose

Execute the validated flow with full monitoring, checkpointing, and resume capability.

### 8.2 Execution Engine

The runner is a simple Python process that traverses the step graph:

```python
def run_flow(flow_id, resume_from=None):
    state = load_state(flow_id, resume_from)
    graph = load_graph(flow_id)

    current = resume_from or graph.entry_point

    while current is not None:
        step = graph.get_step(current)
        try:
            result = step.execute(state.context)
            state.record(current, result)
            current = graph.next(current, result)
        except RetryableError as e:
            if state.retry_count(current) < step.max_retries:
                state.increment_retry(current)
                continue  # retry same step
            else:
                current = step.on_error  # error branch or None (fail)
        except FatalError as e:
            log_fatal(flow_id, current, e)
            save_state(flow_id, state)
            raise

    save_state(flow_id, state, status="completed")
```

### 8.3 Checkpoint & Resume

```
┌──────────────────────────────────────────────────┐
│                SQLite State Store                 │
│                                                  │
│  flows                                           │
│  ├── flow_id TEXT PRIMARY KEY                    │
│  ├── status TEXT (running|paused|failed|done)    │
│  ├── current_step TEXT                           │
│  ├── context_json TEXT                           │
│  ├── created_at TIMESTAMP                        │
│  └── updated_at TIMESTAMP                        │
│                                                  │
│  step_results                                    │
│  ├── flow_id TEXT                                │
│  ├── step_id TEXT                                │
│  ├── attempt INT                                 │
│  ├── status TEXT (ok|error|skipped)              │
│  ├── input_json TEXT                             │
│  ├── output_json TEXT                            │
│  ├── started_at TIMESTAMP                        │
│  ├── finished_at TIMESTAMP                       │
│  └── error_detail TEXT                           │
└──────────────────────────────────────────────────┘
```

Resume command: `python -m flow_exec resume --flow-id <id>`

The runner reads the last completed step from SQLite, reconstructs context from stored outputs, and continues from the next step. Steps that already succeeded are skipped (idempotency by checkpoint, not by re-execution).

### 8.4 Doom Loop Protection (Runtime)

Three layers of runtime protection beyond the static analysis in Stage D:

| Mechanism | Scope | Trigger | Action |
|---|---|---|---|
| **Step counter** | Per loop construct | Exceeds `max_iterations` | Break loop, log, continue to `on_error` |
| **LLM call counter** | Global | Exceeds `config.doom_loop.max_llm_calls` | Pause flow, alert human |
| **Output similarity** | Per `llm_call` step | Last N outputs cosine similarity > threshold | Pause flow, alert human |

### 8.5 Monitoring

The engine emits structured JSON logs to stdout. No custom monitoring system.

```json
{
  "timestamp": "2026-03-23T14:30:00Z",
  "flow_id": "flow-001",
  "step_id": "step_3",
  "event": "step_completed",
  "duration_ms": 1240,
  "tokens_used": 850,
  "retry_count": 0,
  "output_preview": "..."
}
```

Consumption is left to existing tooling:
- **Development:** `tail -f` or `jq` on log file
- **Production:** Pipe to any log aggregator (ELK, Loki, CloudWatch)

### 8.6 Human Notification Channels

When the engine hits a `human_gate` step or a doom loop trigger, it notifies via configured channels:

```yaml
notifications:
  channels:
    - type: stdout          # always available
    - type: webhook         # HTTP POST to a URL
      url: "https://..."
    - type: telegram        # if OpenClaw is configured
      bot_token_ref: env.TELEGRAM_BOT_TOKEN
      chat_id_ref: env.TELEGRAM_CHAT_ID
```

---

## 9. Version Control Integration

### 9.1 Repository Structure

```
appleseed-flows/
├── flows/
│   └── <flow-name>/
│       ├── intent.md               # Stage A output (immutable after creation)
│       ├── compilation_notes.md    # Stage B metadata
│       ├── flow.yaml               # Stage B output (the contract)
│       ├── flow_exec/              # Stage C output (generated code)
│       │   ├── main.py
│       │   ├── steps/
│       │   ├── hooks/
│       │   ├── state.py
│       │   └── requirements.txt
│       ├── tests/                  # Stage D output
│       │   ├── test_schema.py
│       │   ├── test_dry_run.py
│       │   └── test_smoke.py
│       └── .github/workflows/     # Stage D CI
│           └── flow-ci.yml
├── templates/                      # Shared templates (§5.3)
├── tools/                          # Registered tool definitions
└── engine/                         # The Flow Engine itself
```

### 9.2 Commit Protocol

| Event | Commit Message Convention | Branch |
|---|---|---|
| Intent captured | `intent: <flow-name> — initial capture` | `flow/<name>` |
| YAML compiled | `compile: <flow-name> v<version>` | `flow/<name>` |
| Human clarification updated YAML | `compile: <flow-name> — clarification round N` | `flow/<name>` |
| Code generated | `codegen: <flow-name> v<version>` | `flow/<name>` |
| Tests generated | `validate: <flow-name> — tests added` | `flow/<name>` |
| All validations pass | `release: <flow-name> v<version>` | merge to `main` |

### 9.3 Branching Model

```
main ──────────────────────────────────●─────────────── (only validated flows)
                                      ▲
flow/my-task ──●──●──●──●──●──●──●───┘
               A   B  B  B  C  D  D   (stage transitions = commits)
```

---

## 10. Shared Infrastructure

### 10.1 Template Library

Templates are versioned YAML fragments stored in `templates/`. They are included by reference in `flow.yaml`:

```yaml
steps:
  - id: env_setup
    template_ref: "templates/env_preparation@v1.2"
    config:
      required_tools: ["python3", "curl"]
      required_env_vars: ["API_KEY", "DB_URL"]
```

The codegen engine resolves template references at Stage C, inlining them into the generated code.

### 10.2 Hook Registry

All available hooks (builtin + custom) are registered in `engine/hooks/registry.yaml`:

```yaml
hooks:
  - id: validate_schema
    type: builtin
    entrypoint: hooks.builtins.validate_schema
  - id: doom_loop_check
    type: builtin
    entrypoint: hooks.builtins.doom_loop_check
  - id: my_custom_check
    type: tool_call
    tool_id: custom_validator
    entrypoint: hooks.custom.my_custom_check
```

### 10.3 Tool Registry

External tools callable by `tool_call` steps:

```yaml
tools:
  - id: web_search
    type: http
    endpoint: "https://api.search.example/v1/search"
    auth: bearer_token
    input_schema: { query: string, max_results: int }
    output_schema: { results: [{ title: string, url: string, snippet: string }] }

  - id: code_executor
    type: subprocess
    command: "python3 -c"
    sandbox: true
    timeout: 30

  - id: file_writer
    type: local
    entrypoint: tools.file_writer.write
```

---

## 11. Technology Choices

| Concern | Choice | Rationale |
|---|---|---|
| Primary language | Python 3.11+ | Deepest agent ecosystem, simplest deployment |
| Code generation | Jinja2 templates | Deterministic, well-understood, fast |
| State storage | SQLite | Self-contained, no server, ACID, portable |
| Version control | Git (bare) | Universal, no abstraction needed |
| CI | GitHub Actions or GitLab CI | Mature, well-documented |
| Testing | pytest | Standard, extensible |
| Logging | structlog → stdout (JSON) | Zero infrastructure, pipe anywhere |
| LLM client | litellm or raw HTTP | Provider-agnostic, simple |
| Schema validation | jsonschema (Python) | Standard, fast |
| Similarity detection | sentence-transformers (local) or BGE-M3 | For doom loop output comparison |

---

## 12. Open Questions & Risks

### 12.1 Unresolved Design Decisions

| Question | Options | Consideration |
|---|---|---|
| How expressive should `transform` expressions be? | Jinja2-only vs. allow Python expressions | More power = more security risk |
| Should `parallel` use threads, processes, or async? | Threading for I/O-bound (likely), multiprocessing for CPU-bound | Most agent steps are I/O-bound (LLM calls) |
| How to handle `subflow` versioning? | Pin exact version vs. allow semver range | Exact pin is safer; range is more flexible |
| Should the engine itself be distributed? | Single-process vs. worker pool | Start single-process; add distribution only if proven necessary |

### 12.2 Known Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| YAML schema is too rigid for real workflows | Medium | Start with current schema, track every case where it's insufficient, evolve deliberately |
| Stage B LLM generates invalid YAML despite schema prompt | High | Schema validation + self-correction loop (max 3 retries) + human escalation |
| Generated code has bugs not caught by smoke tests | Medium | Layer 4 (POC test) with real inputs + human review for high-stakes flows |
| SQLite checkpoint corruption on hard crash | Low | WAL mode + periodic backup + crash recovery test in CI |

---

## 13. Implementation Roadmap

### Phase 1 — Foundation (Weeks 1-3)

- [ ] Define and freeze YAML DSL schema v1.0
- [ ] Build schema validator (jsonschema)
- [ ] Build 3 core Jinja2 code templates: `llm_call`, `tool_call`, `branch`
- [ ] Build minimal runner with SQLite checkpointing
- [ ] Build 3 builtin hooks: `validate_schema`, `log_io`, `doom_loop_check`
- [ ] Manual test: hand-write a `flow.yaml`, generate code, run it

### Phase 2 — Stage B Compiler (Weeks 4-6)

- [ ] Build LLM compilation prompt with schema, templates, clarification protocol
- [ ] Integrate Knowledge Graph query (read-only)
- [ ] Integrate Appleseed Memory query (read-only)
- [ ] Build clarification loop (human Q&A via CLI or Telegram)
- [ ] Build template library with 3 starter templates

### Phase 3 — Validation & CI (Weeks 7-8)

- [ ] Build 4-layer validation pipeline
- [ ] Build CI config generator
- [ ] Build Git commit automation
- [ ] End-to-end test: intent → YAML → code → validate → execute

### Phase 4 — Remaining Step Types & Hardening (Weeks 9-12)

- [ ] Add `loop`, `parallel`, `subflow`, `human_gate`, `checkpoint`, `transform` step types
- [ ] Add notification channels (webhook, Telegram)
- [ ] Resume testing under various failure modes
- [ ] Performance benchmarking
- [ ] Documentation

---

## Appendix A — Example Flow

### A.1 Human Intent

> "I want a flow that takes a research question, searches the web for relevant papers, summarizes the top 5, and writes a report. I should approve the report before it's saved."

### A.2 Generated YAML

```yaml
flow:
  id: "research-report-001"
  version: "0.1.0"
  name: "Research Question → Report"
  description: "Search papers, summarize top 5, generate report with human approval"
  tags: ["research", "report"]

config:
  timeout_seconds: 3600
  max_step_retries: 2
  checkpoint_strategy: after_each_step
  log_level: info
  doom_loop:
    max_iterations: 10
    max_llm_calls: 30
    similarity_threshold: 0.9

variables:
  - name: research_question
    type: string
    source: input
  - name: search_results
    type: json
    source: step_output
  - name: summaries
    type: list
    source: step_output
  - name: report
    type: string
    source: step_output

steps:
  - id: search_papers
    name: "Search for relevant papers"
    type: tool_call
    input:
      schema: { query: string }
      source: { query: "variables.research_question" }
    output:
      schema: { results: [{ title: string, url: string, abstract: string }] }
    config:
      tool_id: web_search
      tool_params: { max_results: 10 }
    hooks:
      post: [validate_schema, log_io]
    next: rank_papers

  - id: rank_papers
    name: "Select top 5 most relevant papers"
    type: llm_call
    input:
      schema: { question: string, papers: list }
      source:
        question: "variables.research_question"
        papers: "search_papers.output.results"
    output:
      schema: { top_5: [{ title: string, url: string, abstract: string, relevance_reason: string }] }
    config:
      model: "claude-sonnet-4-20250514"
      prompt_template: |
        Given the research question: {{question}}
        Rank these papers by relevance and return the top 5 with reasons.
        Papers: {{papers}}
      temperature: 0.2
      response_format: json
    hooks:
      post: [validate_schema, log_io]
    next: summarize_loop

  - id: summarize_loop
    name: "Summarize each of the top 5 papers"
    type: loop
    input:
      source: { items: "rank_papers.output.top_5" }
    config:
      over: "items"
      body_steps: [summarize_one]
      max_iterations: 5
    next: write_report

  - id: summarize_one
    name: "Summarize a single paper"
    type: llm_call
    input:
      schema: { paper: object }
      source: { paper: "loop.current_item" }
    output:
      schema: { summary: string, key_findings: [string] }
    config:
      model: "claude-sonnet-4-20250514"
      prompt_template: |
        Summarize this paper in 200 words. Extract 3-5 key findings.
        Paper: {{paper}}
      temperature: 0.3
      response_format: json
    hooks:
      post: [validate_schema, log_io, doom_loop_check]

  - id: write_report
    name: "Compile summaries into a report"
    type: llm_call
    input:
      schema: { question: string, summaries: list }
      source:
        question: "variables.research_question"
        summaries: "summarize_loop.output.collected"
    output:
      schema: { report_markdown: string }
    config:
      model: "claude-sonnet-4-20250514"
      prompt_template: |
        Write a research report answering: {{question}}
        Based on these paper summaries: {{summaries}}
        Format as markdown with sections: Overview, Key Findings, Analysis, Conclusion.
      temperature: 0.4
      max_tokens: 4000
    hooks:
      post: [validate_schema, log_io]
    next: human_review

  - id: human_review
    name: "Human reviews and approves the report"
    type: human_gate
    input:
      source: { report: "write_report.output.report_markdown" }
    config:
      prompt: "Please review the generated report. Approve or reject with feedback."
      timeout_seconds: 86400
    next: save_report
    on_error: write_report

  - id: save_report
    name: "Save the approved report"
    type: tool_call
    config:
      tool_id: file_writer
      tool_params:
        path: "outputs/report_{{flow.id}}.md"
        content: "write_report.output.report_markdown"
    hooks:
      post: [log_io]
    next: null
```

---

## Appendix B — Glossary

| Term | Definition |
|---|---|
| **Flow** | A complete workflow definition: YAML + generated code + tests |
| **Step** | A single unit of work within a flow |
| **Hook** | A validation or side-effect function that runs at step boundaries |
| **Template** | A reusable flow fragment (YAML) for common patterns |
| **Checkpoint** | A serialized snapshot of flow state at a point in time |
| **Doom loop** | A condition where the flow repeats without progress |
| **Gate** | A step that requires human approval to proceed |
| **DSL** | Domain-Specific Language — the YAML schema defined in §3 |
| **Compilation** | The process of transforming human intent into structured YAML (Stage B) |
| **CodeGen** | The process of transforming YAML into executable code (Stage C) |

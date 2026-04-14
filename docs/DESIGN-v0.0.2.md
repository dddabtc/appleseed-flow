# Appleseed Flow — Design Document (v0.0.2)

## Changelog

| Version | Date | Summary |
|---------|------|---------|
| v0.0.1 | 2025-07-21 | Original design document |
| v0.0.2 | 2026-03-23 | Architecture review refinements — error taxonomy, cost budgeting, secrets management, subflow error propagation, tool_call extensibility, git usage clarification, simplified doom loop detection, Stage B depth, swappable state interface, recommended first flow |

---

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
- Types: `llm` (LLM executes), `tool_call` (function call), `human` (human input), `gate` (validation check), `branch` (conditional routing), `subflow` (nested flow invocation)
- Each step is independently executable

> **Changed in v0.0.2:** Renamed `tool` type to `tool_call` for clarity and added `branch` and `subflow` types. See §Tool Call as Extensibility Mechanism for rationale.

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

  config:
    budget:
      max_cost_usd: 5.00
      warn_at_pct: 80
      track_by: [flow, step, model]

  secrets:
    - name: CUSTOMER_API_KEY
      required: true
      description: "API key for customer history service"
    - name: SMTP_PASSWORD
      required: false
      description: "SMTP password for email notifications"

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
      on_error:
        transient: { action: retry, max: 3, backoff: exponential }
        rate_limit: { action: retry, backoff: fixed, delay_seconds: 60 }
        fatal: { action: pause_and_notify }

    - id: lookup_history
      name: "Lookup Customer History"
      type: tool_call
      tool: customer_history_lookup
      input:
        ticket_id: "{{ticket_id}}"
        api_key: "{{secrets.CUSTOMER_API_KEY}}"
      output:
        history: { type: array }
      on_error:
        auth_failure: { action: pause_and_notify, message: "Customer API key invalid or expired" }
        transient: { action: retry, max: 3, backoff: exponential }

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
      type: tool_call
      tool: send_customer_response
      input:
        ticket_id: "{{ticket_id}}"
        response: "{{draft}}"

  on_error:
    default: pause_and_notify
    max_retries: 3
```

> **Changed in v0.0.2:** Added `config.budget`, `secrets`, per-step `on_error` with error type routing, renamed `tool` → `tool_call`. See corresponding sections below for details.

## Error Taxonomy

> **New in v0.0.2:** Structured error classification replaces the flat retry/fail model.

Every error raised during step execution is classified into one of five types:

| Error Type | Meaning | Default Action |
|------------|---------|----------------|
| `transient` | Temporary failure (network timeout, 5xx) | Retry with exponential backoff |
| `auth_failure` | Authentication/authorization failed | Pause, notify human |
| `rate_limit` | Rate limit hit (429, quota exceeded) | Retry with provider-specific delay |
| `schema_violation` | Output doesn't match expected schema | Retry step (likely a bug in YAML or tool) |
| `fatal` | Unrecoverable (invalid config, missing resource) | Fail execution, notify |

Each step's `on_error` block can route differently based on error type:

```yaml
on_error:
  transient: { action: retry, max: 3, backoff: exponential }
  auth_failure: { action: pause_and_notify }
  rate_limit: { action: retry, backoff: fixed, delay_seconds: 60 }
  schema_violation: { action: retry, max: 2, feedback: true }
  fatal: { action: fail }
```

If a step doesn't specify `on_error`, the flow-level `on_error.default` applies with the error type passed through for logging.

The engine classifies errors automatically where possible (HTTP status codes, known exception types) and allows tools to raise typed errors explicitly.

## Cost Budgeting

> **New in v0.0.2:** Per-flow cost tracking and enforcement.

```yaml
config:
  budget:
    max_cost_usd: 5.00
    warn_at_pct: 80
    track_by: [flow, step, model]
```

- **Before each LLM call**, the engine checks accumulated cost against `max_cost_usd`.
- At `warn_at_pct` (default 80%), a warning is emitted to the execution log.
- If the budget is exceeded, the step fails with error type `fatal` and message `"budget_exceeded"`.
- Cost is tracked per `track_by` dimensions and recorded in the execution metrics.
- Tool calls that incur costs (paid APIs) can report cost via their return value: `{ "result": ..., "_cost_usd": 0.02 }`.
- LLM adapter implementations must return token counts; the engine calculates cost from a configurable price table.

## Secrets Management

> **New in v0.0.2:** Explicit secrets handling.

Secrets are **environment variables**, referenced by name in flow YAML, **never stored in flow files**.

```yaml
secrets:
  - name: OPENAI_API_KEY
    required: true
    description: "OpenAI API key for LLM steps"
  - name: SLACK_WEBHOOK_URL
    required: false
    description: "Slack webhook for notifications"
```

Rules:
1. The engine reads secrets from environment variables at execution start.
2. Required secrets that are missing cause immediate `fatal` error before any step runs.
3. Secrets are available in templates as `{{secrets.SECRET_NAME}}`.
4. Secrets are **redacted** from all logs, execution history, and error messages.
5. Flow files must never contain secret values — only references.
6. The `secrets` section serves as documentation: what secrets the flow needs and why.

## Subflow Error Propagation

> **New in v0.0.2:** Structured error detail from subflows.

When a step invokes a subflow and that subflow fails, the parent receives structured error detail — not just "failed".

```yaml
- id: run_data_pipeline
  type: subflow
  flow_id: data-pipeline-v2
  error_propagation: full  # full | summary | opaque
```

| Mode | Parent receives |
|------|----------------|
| `full` | Complete error chain: failing step id, error type, message, stack trace |
| `summary` | Error type + message from the failing step (no internal step details) |
| `opaque` | Only "subflow failed" — useful for isolation/security boundaries |

Default: `summary`.

## Tool Call as Extensibility Mechanism

> **New in v0.0.2:** Explicit documentation of the extensibility model.

The step type set is deliberately finite: `llm`, `tool_call`, `human`, `gate`, `branch`, `subflow`. This works **because `tool_call` is the open-ended extensibility point**.

Any capability the engine doesn't have natively can be added as a tool:
- Send an email → `tool_call` to an email tool
- Query a database → `tool_call` to a DB query tool
- Call a third-party API → `tool_call` to an HTTP tool
- Run a shell command → `tool_call` to an exec tool

The engine does not need new step types to gain new capabilities. The tool registry is the extension surface. This is a feature, not a limitation.

Tool contract:
```python
class Tool(Protocol):
    name: str
    description: str
    input_schema: dict   # JSON Schema
    output_schema: dict  # JSON Schema

    async def execute(self, input: dict, context: ExecutionContext) -> ToolResult: ...

@dataclass
class ToolResult:
    output: dict
    cost_usd: float = 0.0
    error: Optional[ToolError] = None

@dataclass
class ToolError:
    type: str       # One of the error taxonomy types
    message: str
    retryable: bool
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
│                       │                 │
│                ┌──────────────┐         │
│                │ Cost Tracker │         │
│                └──────────────┘         │
└─────────────────────────────────────────┘
```

### Execution Loop

1. **Load** flow definition from YAML
2. **Validate** secrets availability and budget configuration
3. **Initialize** execution state (or resume from checkpoint)
4. **For each step:**
   a. Read current step definition
   b. Check cost budget (for LLM/paid tool steps)
   c. Prepare input from state (template rendering)
   d. Execute step (LLM call / tool call / human wait / gate check / branch / subflow)
   e. Classify any errors using the error taxonomy
   f. Validate output against schema
   g. Write output to state
   h. Checkpoint state to persistence
   i. Advance to next step (or follow branch)
5. **Complete** or **fail** with full execution record

> **Changed in v0.0.2:** Added steps 2, 4b, 4e, 4i (branch support). Secrets are validated upfront; cost is checked before expensive calls; errors are classified.

### Key Design Decisions

1. **One LLM call per step** — prevents the model from "running ahead" or skipping
2. **State checkpoint after every step** — enables resume after crash
3. **Output validation before advance** — catches errors early
4. **Minimal context per step** — only current step description + relevant prior outputs, not full history

## State Persistence

> **Changed in v0.0.2:** State interface is now abstract/swappable. SQLite is the default for v1; Postgres/Redis can be swapped in without changing flow code.

The state persistence layer is accessed through an abstract interface:

```python
class StateStore(Protocol):
    async def save_checkpoint(self, execution_id: str, state: dict) -> None: ...
    async def load_checkpoint(self, execution_id: str) -> Optional[dict]: ...
    async def append_history(self, execution_id: str, entry: dict) -> None: ...
    async def get_history(self, execution_id: str) -> list[dict]: ...
    async def save_flow_snapshot(self, execution_id: str, flow: dict) -> None: ...
```

**v1 implementations:**
- **SQLite** (default): Single-file database per workspace. Good for development and single-machine production use.
- **File-based** (fallback): JSON files for environments where SQLite isn't available.

**Future implementations** (v2+):
- **PostgreSQL**: For multi-machine deployments and concurrent execution queries.
- **Redis**: For high-throughput execution state with TTL-based cleanup.

Storage layout (logical, regardless of backend):
```
Per execution:
  - state        → Current state snapshot (checkpoint)
  - history      → Ordered step-by-step log entries
  - flow         → Snapshot of flow definition used
  - metrics      → Cost, timing, token usage
```

Flow code and step implementations never import a specific store — they receive a `StateStore` instance from the engine.

## Error Handling / Retry

> **Changed in v0.0.2:** Error handling now uses the structured error taxonomy. See §Error Taxonomy above for classification details.

- **Step-level retry**: configurable per step, routed by error type (max_retries, backoff strategy)
- **Validation failure**: classified as `schema_violation`, retry the step with error feedback in prompt
- **LLM failure**: classified as `transient` or `rate_limit`, retry with appropriate backoff
- **Auth failure**: classified as `auth_failure`, pause execution, notify human
- **Unrecoverable error**: classified as `fatal`, fail execution with full error detail
- **Flow-level timeout**: configurable overall timeout, fires as `fatal`
- **Budget exceeded**: classified as `fatal` with message `budget_exceeded`

## Doom Loop Detection

> **Changed in v0.0.2:** Simplified for v1. Embedding-based similarity detection is deferred to v2.

A doom loop occurs when a step retries repeatedly without making progress. v1 detection uses three signals:

1. **Exact-match dedup**: If the LLM produces the exact same output twice in a row for the same step, it's looping.
2. **Output length anomaly**: If output length varies by <5% across 3+ retries, likely stuck.
3. **Step retry counter**: Hard ceiling per step (configurable, default 5). No step runs more than this many times regardless of error type.

When a doom loop is detected, the step fails with error type `fatal` and message `doom_loop_detected`. The execution pauses for human intervention.

**v2 (deferred):** Embedding-based similarity detection for catching semantically-identical-but-textually-different outputs. Only worth adding when there's evidence of subtle loops that exact-match misses.

## Stage B: Flow Generation (Depth)

> **Changed in v0.0.2:** Added detailed specification for how Stage B works. This is the highest-risk stage and should be prototyped first.

Stage B is where a human's intent becomes a YAML flow definition. This is the most complex and highest-risk stage.

### Tool Discovery

The LLM needs to know what tools are available to compose flows. The engine provides a **tool registry query interface**:

```python
class ToolRegistry:
    def list_tools(self) -> list[ToolSummary]: ...
    def get_tool(self, name: str) -> ToolDefinition: ...
    def search_tools(self, capability: str) -> list[ToolSummary]: ...
```

During Stage B, the LLM receives:
1. A summary of all registered tools (name + one-line description)
2. On request, full tool definitions (input/output schema, examples)
3. Saved flow templates as examples of common patterns

### Step Granularity Decisions

The LLM decides step granularity based on:
- **One LLM call = one step** (never bundle multiple LLM calls)
- **One tool invocation = one step** (even if logically related)
- **Validation/branching = separate steps** (not embedded in tool steps)
- **Rule of thumb**: if a step needs to retry independently, it should be its own step

### Conflicting Constraints

When the human's requirements conflict (e.g., "fast AND thorough"), Stage B should:
1. Identify the conflict explicitly
2. Ask the human to prioritize (via `human` step type)
3. Record the resolution in the flow's metadata

### Prototype Priority

**Stage B should be prototyped first.** If the engine can't reliably generate correct YAML flows from human intent, nothing else matters. The recommended approach:
1. Start with flow templates (not generation from scratch)
2. Add template composition (combine two templates)
3. Then add free-form generation with template guidance
4. Measure FCR/SCR at each stage

## Git Usage (Versioning and Auditability)

> **Changed in v0.0.2:** Clarified that Git is for versioning and auditability, NOT orchestration.

Git is used to version flow definitions and track the evolution of flows across Stages A–D. However:

1. **Git is not in the execution path.** The engine does not depend on git operations succeeding to execute a flow.
2. **Write to disk first, commit as a batch.** When a stage completes (e.g., Stage B produces a YAML flow), the result is written to disk immediately. Git commit happens as a batch operation after the stage succeeds.
3. **Git failure is non-fatal.** If `git commit` fails, the engine logs a warning but does not block execution. The flow file is already on disk.
4. **Commit points:**
   - Stage A complete → commit human input
   - Stage B complete → commit generated YAML
   - Stage C complete → commit generated code
   - Stage D complete → commit test results and CI config
5. **Tags for milestones:** Each flow version that passes Stage D gets a git tag for easy rollback.

## LLM-Agnostic Design

```python
class LLMAdapter(Protocol):
    async def complete(self, prompt: str, **kwargs) -> LLMResult: ...

@dataclass
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int
    model: str
    cost_usd: float  # Calculated from token counts + price table

# Implementations
class OpenAIAdapter(LLMAdapter): ...
class AnthropicAdapter(LLMAdapter): ...
class LocalModelAdapter(LLMAdapter): ...
```

> **Changed in v0.0.2:** `LLMAdapter.complete` now returns `LLMResult` with token counts and cost, instead of a plain string. Required for cost budgeting.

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
- **Cost per step and per flow** (new in v0.0.2)
- **Error type distribution** (new in v0.0.2)

These feed directly into the FCR/SCR/OCR/SR/HSR metrics defined in the research program.

## Recommended First Flow

> **New in v0.0.2:** Start with this flow, not the research report.

The first flow to implement should be **website health check**, not a research report. Rationale: it exercises the core pipeline (tool_call → branch → tool_call) without requiring LLM-heavy steps, making it ideal for validating the engine's fundamentals.

```yaml
flow:
  id: website-health-check
  version: "1.0"
  description: "Check website health and alert on failure"

  inputs:
    url: { type: string, required: true }
    alert_channel: { type: string, default: "stdout" }

  steps:
    - id: check_health
      name: "HTTP Health Check"
      type: tool_call
      tool: http_request
      input:
        method: GET
        url: "{{url}}"
        timeout_seconds: 10
      output:
        status_code: { type: integer }
        response_time_ms: { type: integer }
        body_snippet: { type: string }

    - id: evaluate_status
      name: "Evaluate Health"
      type: branch
      conditions:
        - if: "status_code >= 200 and status_code < 300"
          goto: report_healthy
        - if: "status_code >= 500"
          goto: alert_down
        - else:
          goto: alert_degraded

    - id: report_healthy
      name: "Report Healthy"
      type: tool_call
      tool: send_notification
      input:
        channel: "{{alert_channel}}"
        message: "✅ {{url}} is healthy ({{status_code}}, {{response_time_ms}}ms)"
      terminal: true

    - id: alert_down
      name: "Alert Down"
      type: tool_call
      tool: send_notification
      input:
        channel: "{{alert_channel}}"
        message: "🔴 {{url}} is DOWN ({{status_code}})"
        severity: critical
      terminal: true

    - id: alert_degraded
      name: "Alert Degraded"
      type: tool_call
      tool: send_notification
      input:
        channel: "{{alert_channel}}"
        message: "🟡 {{url}} returned {{status_code}}"
        severity: warning
      terminal: true

  on_error:
    default: pause_and_notify
    max_retries: 2
```

This flow validates:
- YAML parsing and schema validation
- `tool_call` execution
- `branch` step with conditional routing
- State passing between steps
- Terminal step handling
- Error handling basics

## Economic Step Budgeting

> **New in v0.0.2:** Auto-calculate optimal step limits from model pricing and error cost.

### The Problem

More agent steps → higher pass rate (fewer errors), but also higher compute cost. With expensive models like Opus 4.6 ($15/$75 per M tokens), every extra step costs real money. With free local models, compute is free but latency isn't. The optimal step count depends on the economics.

### Three Strategies

```yaml
config:
  step_budget:
    strategy: fixed | economic | unlimited
```

| Strategy | Behavior |
|----------|----------|
| `fixed` | Use `max_steps` directly. Simple ceiling. |
| `economic` | Auto-calculate optimal N from pricing + error cost. |
| `unlimited` | No step limit (doom loop protection still applies). |

### The Economic Model

The engine finds the step count N that minimizes total cost:

```
total_cost(N) = num_cases × compute_cost(N) + (1 - pass_rate(N)) × num_cases × error_cost_per_error
```

**Pass rate model** — exponential saturation:

```
pass_rate(n) = max_rate × (1 - e^(-k × n))
```

Calibrated from SOPBench bank domain data: 10 steps → 64% pass rate, ceiling ~92%.

**Cost model** — each step's input grows linearly with conversation history:

```
step_cost(i) = (new_input(i) × input_price + cached_input(i) × cache_price + output × output_price) / 1M
```

Where `new_input(i)` grows with step number because prior conversation accumulates.

### YAML Configuration

```yaml
config:
  step_budget:
    strategy: economic
    max_cost_per_case_usd: 1.00
    error_cost_usd: 40          # Cost of a single case failure
    model_cost:
      input_per_m_tokens: 15.0  # $/M tokens
      output_per_m_tokens: 75.0
      cache_read_per_m_tokens: 1.5
      cache_hit_rate: 0.9
    avg_tokens_per_step:
      input_new: 800
      input_cached: 2000
      output: 200
    # Engine auto-calculates optimal step limit from these
```

### Example Calculations

| Model | Input $/M | Output $/M | Cache $/M | Cache Hit | Optimal Steps | Pass Rate | Compute/Case | Error Cost (50 cases) | Total |
|-------|-----------|------------|-----------|-----------|---------------|-----------|-------------|----------------------|-------|
| Local 9B | $0 | $0 | $0 | 0% | **30** | ~90% | $0.00 | $200 | $200 |
| GPT-5 (est.) | $10 | $30 | $2.5 | 50% | **~20** | ~85% | ~$0.04 | $300 | $400 |
| Opus 4.6 | $15 | $75 | $1.5 | 90% | **~22** | ~86% | ~$0.03 | $280 | $360 |
| Expensive model | $60 | $200 | $5 | 50% | **~12** | ~75% | ~$0.12 | $500 | $800 |

**Key insight for local/free models:** With $0 marginal compute cost, the optimizer defaults to 30 steps. This eliminates nearly all `action_not_called` failures while keeping latency reasonable (~2 min/step × 30 = ~1 hr max per complex case).

**Key insight for expensive models:** At $60/$200 per M tokens, each additional step after ~12 costs more than the error reduction it provides. The engine stops early and accepts a higher error rate.

### Dynamic Per-Case Budgeting

When `dynamic: true`, the engine adjusts step budget per case based on estimated complexity:

```yaml
config:
  step_budget:
    strategy: economic
    dynamic: true  # adjust per case based on estimated complexity
```

| Complexity | Tools | Dependencies | Budget Multiplier |
|-----------|-------|-------------|-------------------|
| Simple | 1-2 | None | 0.6× base |
| Medium | 3-4 | Optional | 1.0× base |
| Complex | 5+ | Yes | 1.4× base |

Total budget across all cases stays within the economic optimum. Simple cases free up budget for complex ones.

### Integration with Runner

The runner resolves the step budget at flow start:

1. **`economic`**: calls `calculate_optimal_steps()`, logs the calculation, uses the result as max step count
2. **`fixed`**: uses `max_steps` directly
3. **`unlimited`**: no step limit (doom loop detection still active)

When the step count is exhausted, the runner raises a `fatal` error with message `step_budget_exhausted`.

### Implementation

- **`engine/budget.py`**: Core calculator — pass rate model, cost model, optimizer, dynamic budgeting
- **`engine/schema.py`**: JSON Schema for `step_budget` config validation
- **`engine/runner.py`**: Integration — resolves budget at start, enforces during execution
- **`tests/test_budget.py`**: Full test coverage — pass rate model, cost model, optimizer, dynamic budgeting, runner integration, schema validation

## Non-Goals (v1)
- Visual flow editor
- Real-time streaming within steps
- Multi-flow orchestration (that's appleseed-orchestrator's job)
- Dynamic flow modification during execution
- Embedding-based doom loop detection (deferred to v2)

---

## Persistence & Resume Semantics

### Problem

Long-running experiments (autoresearch loops, benchmark sweeps, multi-round evaluations) fail silently when state lives only in transient memory or `/tmp`. A process restart, machine reboot, or session reset loses all progress.

### Solution

Appleseed Flow provides first-class persistence via `config.persistence` in the flow YAML:

```yaml
config:
  persistence:
    root_dir: ./runs/my-experiment   # workspace-relative, durable
    ledger_file: ledger.jsonl        # append-only experiment history
    status_file: status.json         # execution snapshot for resume
    checkpoint_every_step: true      # write after each step
    resume: true                     # auto-detect and resume interrupted runs
    artifact_policy: all             # none | on_error | all
```

### Behavior

1. **Directory creation**: On flow start, `root_dir/<flow_id>/` and `artifacts/` are created.
2. **Append-only ledger**: Every execution event (start, step_pre, step_post, finish) is appended as a JSON line to the ledger. Lines are never overwritten.
3. **Status snapshot**: After each step (if `checkpoint_every_step: true`), the full execution state is written to `status_file`. This overwrites the previous snapshot.
4. **Artifacts**: When `artifact_policy` is `all`, per-step outputs are saved. When `on_error`, artifacts are saved only on failure.
5. **Auto-resume**: When `resume: true`, the runner checks `status_file` on startup. If it finds an execution with status `running`, `pending`, `paused`, or `failed`, it resumes from that checkpoint instead of starting fresh.

### Design Rationale

- **Durability over convenience**: Experiments that take hours should not depend on process lifetime.
- **Append-only ledger**: Prevents data loss; enables post-hoc analysis of the full execution history.
- **Workspace-relative paths**: Keeps artifacts version-controllable and portable. Never defaults to `/tmp`.
- **Opt-in**: Flows without `config.persistence` behave exactly as before (SQLite checkpoints only).
- **Compatible with SQLite checkpoints**: File-based persistence supplements (not replaces) the existing SQLite state store.

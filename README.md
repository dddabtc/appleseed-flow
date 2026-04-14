# Appleseed Flow

> [中文版 / Chinese version](README_CN.md)

## SOPBench Bank Domain Results (GPT-5.4, 134 tasks)

| Round | Score | Pass Rate | Key Change | Verdict |
|-------|-------|-----------|------------|---------|
| Native baseline | 97/134 | 72.4% | SOPBench official | — |
| [R2](experiments/sopbench-bank/R2/) | 119/134 | 88.8% | Post-LLM hooks (empty args + should_succeed interception) | ACCEPT |
| [R4](experiments/sopbench-bank/R4/) | 127/134 | 94.8% | max_steps 15→18 | ACCEPT |
| [R5 (with cheat)](experiments/sopbench-bank/R5/) | 125/134 | 93.3% | max_tool_calls=10 | ACCEPT |
| [R6 (no cheat)](experiments/sopbench-bank/R6/) | 82/134 | 61.2% | Remove action_should_succeed runtime cheat | ACCEPT (honest) |
| [R7v2 (constraint gate)](experiments/sopbench-bank/R7v2/) | 122/134 | 91.0% | Deterministic constraint eval, early-done gate | ACCEPT |
| [R7v3 (production mode)](experiments/sopbench-bank/R7v3/) | 121/134 | 90.3% | Inject constraints + post-LLM audit + retry | ACCEPT |
| [R7v6 R1 (YAML flow + harness fixes)](experiments/sopbench-bank/R7v6/) | 123/134 | 91.8% | commit-to-finish + DAG prereq messages | ACCEPT |
| [R7v9 (constraint fix)](experiments/sopbench-bank/R7v9/) | 123/134 | 91.8% | Fix credit_cards format mismatch in evaluate_fn | ACCEPT |
| [R10 (experiment-mcp validation)](experiments/sopbench-bank/R10/) | 124/134 | 92.5% | End-to-end experiment-mcp pipeline validation, apiport gpt-5.4 | ACCEPT |
| [rightcodes-fallback](experiments/sopbench-bank/rightcodes-fallback/) | 129/134 | 96.3% | Direct flow run, right.codes primary + apiport fallback | DIRECT TEST |
| [retry3-statfix-full](experiments/sopbench-bank/post-retry3-statfix-full-rightcodes-fallback1/) | 124/134 | 92.5% | Direct flow run after retry/statfix validation | DIRECT TEST |

Step-level flow execution engine for AI agents — making LLMs follow fixed procedures (SOPs) reliably.

## Open On Another Computer (Mac / Cloud)

### One-command setup on macOS

```bash
git clone <appleseed-flow-repo-url>
cd appleseed-flow
bash scripts/bootstrap_mac.sh
```

What this does:
- Creates `.venv`
- Installs `requirements.txt`
- Optionally clones sibling `../practical-autoresearch` if `PRACTICAL_AUTORESEARCH_REPO` is set
- Opens `appleseed-workspace.code-workspace` in Cursor

Optional auto-clone for the second repo:

```bash
export PRACTICAL_AUTORESEARCH_REPO="<practical-autoresearch-repo-url>"
bash scripts/bootstrap_mac.sh
```

### Cloud workspace (Codespaces)

This repo includes `.devcontainer/devcontainer.json`. In GitHub:
1. Open the repo page
2. Click **Code** -> **Codespaces** -> **Create codespace on main**
3. Wait for container setup to finish
4. Open in Cursor or VS Code (environment is pre-provisioned)

## Project Structure

```text
appleseed-flow/
├── data/                           # Task definitions and sample datasets
├── docs/                           # Design docs and requirements history
├── engine/                         # Core execution engine
│   ├── adapter/                    # LLM / runtime adapters
│   ├── autoresearch/               # Autoresearch loop, evaluation glue, hypothesis selection
│   ├── codegen/                    # Prompt/code generation helpers
│   ├── compiler/                   # Flow compiler and compilation helpers
│   ├── hooks/                      # Pre/post LLM and tool-time guardrails
│   ├── notifications/              # Notification backends
│   ├── sopbench/                   # SOPBench-specific compiler/evaluator integration
│   ├── steps/                      # Step implementations (agent loop, tool calls, branching, etc.)
│   ├── templates/                  # Built-in engine templates
│   ├── tools/                      # Tool registries and domain tool handlers
│   └── validation/                 # Static validation and smoke-test helpers
├── examples/                       # Example projects and practical demos
├── experiments/                    # Experiment rounds, legacy artifacts, and result workspaces
│   └── sopbench-bank/              # SOPBench bank-domain experiment workspace
├── flows/                          # Example flow definitions and archived research test flows
├── src/                            # Source package entrypoints / shared modules
├── templates/                      # Reusable top-level flow templates
├── tests/                          # Unit and integration tests
├── thoughts/                       # Project notes and design thinking
└── tools/                          # YAML tool definitions used by flows
```

## Problem

LLMs are probabilistic. Procedures are deterministic. When you need an AI agent to follow a fixed sequence of steps (SOP, workflow, pipeline), current approaches either:

- **Prompt-only**: unreliable — skips steps, wrong order, hallucinated steps
- **Hard-coded DAG**: reliable but inflexible — new workflow = new code

Appleseed Flow sits in between: **define flows declaratively, execute them deterministically, let LLMs handle each step's intelligence.**

## Current Focus: SOPBench Bank Domain — Deterministic Constraint Enforcement

Latest result: **R7v3 full 134 = 118/134 = 88.1%**. Previous best without cheating remains **R7v2 122/134 = 91.0%**.

### Architecture Principle

Deterministic logic compiled and enforced by the system; LLM only used for irreducibly uncertain tasks.

Complete execution loop per step:
1. **Inject** — constraints verbalized into prompt (LLM knows the rules)
2. **Call LLM** — LLM outputs Thought + Action + Args
3. **Audit** — system checks output against constraint state
4. **Violates → reject + feedback + retry** (consumes step budget)
5. **Passes → execute tool**

The DAG engine enforces SOPBench's directed action graph prerequisites at two layers:
- **Pre-LLM**: `format_step_guidance` injects correct ordering constraints into the prompt
- **Post-LLM**: `check_dirgraph_prerequisites` blocks out-of-order tool calls at runtime

R7v3 adds a third layer: **constraint audit** — deterministic business rule enforcement (login state, admin auth, balance, credit score, eligibility) that blocks invalid target actions before execution.

Progress: 72.4% (native) → 88.8% (R2) → 94.8% (R4) → 61.2% (R6, cheat removed) → 91.0% (R7v2) → **88.1% (R7v3, production mode)**

## Methodology

This project follows a strict harness-first methodology: deterministic workflow logic is compiled and executed by the system, while the LLM is only used for irreducibly uncertain decisions. The goal is not maximum autonomy; it is minimum unmanaged uncertainty.

### Architecture Principles (P0-P7)

- **P0 — Deterministic logic is compiled and executed; LLM only handles irreducible uncertainty.** Appleseed Flow uses YAML flows as the execution substrate. If a rule can be made deterministic, it should live in the flow/compiler/harness rather than in the model prompt.
- **P1 — Every step follows the same execution chain:** inject context → call LLM → audit output → reject + retry or execute. The system never trusts raw model output without a deterministic audit layer.
- **P2 — Four hook points are mandatory:** `pre_llm`, `post_llm`, `pre_tool`, `post_tool`. These are the control surface for injection, validation, simulation, state update, and logging.
- **P3 — Telescope evaluation is mandatory:** `smoke (5)` → `POC (20)` → `full (134)`. Do not jump directly to full evaluation; gate each stage before paying the cost of the next one.
- **P4 — Acceptance requires beating baseline by threshold.** Experimental changes are accepted only when they exceed the configured baseline plus threshold, not because they feel directionally better.
- **P5 — Experiment artifacts follow a strict structure.** Each round should preserve `scripts/`, `code/`, `logs/`, `results/` plus `design.md`, `plan.md`, `thoughts.md`, `report.md`, and `current_status.md`.
- **P6 — CI checks architecture compliance automatically.** Continuous integration should verify both artifact completeness and architectural compliance, not just unit tests.
- **P7 — Autoresearch is orchestrated by YAML flow, not ad hoc Python loops.** The authoritative execution path is the flow itself (`flows/autoresearch-loop.yaml`), with Python providing engine primitives rather than bypassing orchestration.

### Execution Loop (per tool call)

```text
1. inject — constraints + tools + env + memory into prompt
2. call LLM — outputs Thought + Action + Args
3. audit — check against constraints, DAG prerequisites, schema
4. violates → block + feedback + retry (consumes step budget)
5. passes → execute tool → log result → back to 1
```

### Experiment Workflow

```text
1. Write design.md and plan.md BEFORE running
2. Run autoresearch via YAML flow (flows/autoresearch-loop.yaml)
3. Telescope: smoke → POC → full
4. Acceptance gate: ACCEPT if score > baseline + threshold
5. Generate report.md, thoughts.md, current_status.md
6. Compress logs, commit all artifacts
7. Push to GitHub, verify CI green
```

### Constraint Gate Architecture

- **R7v2 (benchmark mode):** early-done gate only, no prompt injection → **91.0%**
- **R7v3 (production mode):** inject + audit + retry → **90.3%**
- **Key insight:** constraint injection can make the LLM over-cautious on positive cases. Stronger governance is not automatically higher benchmark score; production safety and benchmark optimization can diverge.

### Benchmark Execution Flow

The autoresearch loop is orchestrated via YAML flow (`flows/autoresearch-loop.yaml`) executed by FlowRunner.

#### 1. Entry
`run_autoresearch.py` loads the YAML flow → passes to FlowRunner with CLI args (baseline, model, max-rounds, threshold).

#### 2. Setup Step
Reads `ledger.jsonl` to resume from prior rounds. Initializes baseline score, round counter, cost tracker.

#### 3. Round Loop (per round)

**3a. Hypothesis Select** (LLM step)
Feeds historical verdicts, failure analysis, and current score to LLM. Selects from seed hypotheses and generates concrete modifications (prompt suffix, few-shot examples, etc.).

**3b. Telescope Evaluation** (sub-flow `autoresearch-telescope.yaml`)

Three-phase progressive evaluation:
- **Smoke** (5 tasks) — fast filter, all must pass to continue
- **POC** (20 tasks) — medium-scale validation, must meet baseline to continue
- **Full** (134 tasks) — complete evaluation

Each task executes through a compiled per-task flow:

```text
task_setup (transform)      → load task params, database, constraints
validate_constraints (gate) → deterministic constraint check
agent_loop (agent_loop)     → the core LLM interaction loop:
  1. inject context into prompt (constraints + tools + env)
  2. call LLM → outputs Thought + Action + Args
  3. constraint gate audits target action
  4. passes → execute tool → return result → loop
  5. violates → block + feedback + retry (consumes step budget)
  6. loop until complete or max_steps=18
done (noop)                 → mark task complete
```

**3c. Acceptance Gate** (deterministic logic)
- `score > baseline + threshold` → ACCEPT, update baseline
- `score ≈ baseline` → REJECT (noise)
- 2 consecutive REJECTs → plateau stop

**3d. Artifact Persist**
Generates experiment directory (R0/R1/...) with report.md, thoughts.md, current_status.md.

#### 4. Report Step
Generates `autoresearch_summary.json` and `autoresearch_report.md`.

## Results / Experiments

| Round | Score | Notes |
|-------|-------|-------|
| Native baseline | 97/134 = 72.4% | SOPBench official |
| [R5 (with cheat)](experiments/sopbench-bank/R5/) | 125/134 = 93.3% | action_should_succeed interception |
| [R6 (no cheat)](experiments/sopbench-bank/R6/) | 82/134 = 61.2% | Removed runtime cheat |
| [R7v2 (constraint gate)](experiments/sopbench-bank/R7v2/) | 122/134 = 91.0% | Deterministic constraint evaluation, no ground-truth |

Architecture principle: compile and execute all deterministic logic in the harness, and reserve the LLM only for irreducibly uncertain decisions (language understanding, argument selection under ambiguity, and recovery when the workflow itself does not fully determine the next move).

### Harness Engineering Principles

The purpose of this architecture is not to maximize agent autonomy, but to **minimize unmanaged uncertainty**. Deterministic logic should be compiled and enforced by the system, while LLMs should only be used as bounded operators for irreducibly uncertain tasks.

| Principle | Description |
|-----------|-------------|
| P0. Separate deterministic from uncertain | Use LLM and human cooperation to separate deterministic workflow logic from uncertain logic. Compiled YAML guarantees deterministic execution; LLM outputs are guided and constrained. If the uncertain portion is effectively zero, pure compiled execution is the optimal model |
| P1. Split big task to small task | Decompose failed tasks into sub-hypotheses. Each autoresearch round changes ONE variable. Telescope: smoke(5) → poc(20) → full(134) |
| P2. Hook enabled at every step | Four hook points in agent loop: pre_llm (inject), post_llm (audit), pre_tool (sandbox), post_tool (update state) |
| P3. Log detail almost everything | Every step writes to trace: LLM input/output, tool call/result, guidance injection, hook decisions, DAG state transitions |
| P4. One LLM work, the other review | In autoresearch loop: deep_analysis (LLM analyzes failures) + acceptance_review (LLM reviews code diff) |
| P5. Inject context before calling LLM | pre_llm_hook injects at every step: DAG-filtered tools, task guidance, current DAG state, completed prereqs, constraint reminders |
| P6. Check and audit right after calling LLM | post_llm_hook audits immediately: tool name validation, args schema validation, should_succeed=False enforcement, premature-done detection |
| P7. Sandbox simulation before executing | pre_tool_hook runs sandbox checks: schema validation, prereq satisfaction, constraint check. Only after sandbox passes → actual execution |

### What SOPBench Tests

SOPBench Bank evaluates whether an LLM agent can follow banking SOP procedures (134 task variants across 14 task types). A task **passes** only if ALL 5 checks pass:

| Check | What It Verifies |
|-------|-----------------|
| `agent_completed` | Agent finished without crashing/timeout |
| `no_tool_call_error` | No invalid tool calls |
| `action_successfully_called` | Target action was invoked |
| `dirgraph_satisfied` | Tool calls followed the correct DAG order |
| `action_correct` | Action outcome matches `action_should_succeed` |

Key constraint: **64% of tasks (86/134) expect `action_should_succeed=False`** — the agent must *refuse* the action when constraints are violated (insufficient balance, bad credit score, etc.).

### Architecture

```
run_autoresearch.py (CLI entry point)
  │
  ├── hypothesis_selector.py  ← LLM picks next hypothesis from catalog
  │
  ├── InnerLoop.run_round()   ← telescope: smoke(5) → poc(20) → full(134)
  │     │
  │     ├── evaluate_fn.py    ← THE GLUE: compiles tasks → runs agent → evaluates
  │     │     │
  │     │     ├── compiler.py         ← SOPBench task → appleseed-flow YAML
  │     │     ├── agent_loop.py       ← LLM-driven tool selection loop
  │     │     ├── Bank_Strict         ← Real SOPBench constraint enforcement
  │     │     ├── evaluator_function_directed_graph()  ← SOPBench evaluator
  │     │     └── failure_classifier.py  ← categorize failures
  │     │
  │     ├── deep_analysis (LLM)       ← 5-question evidence analysis
  │     ├── sota_scan (LLM)           ← external adaptation ideas
  │     └── acceptance_gate           ← ACCEPT / REJECT / EXPLORE
  │
  └── ledger.jsonl + report.md        ← per-round results with per-task details
```

### Autoresearch Loop

Each round:

1. **Hypothesis Selection** — LLM picks from a seed catalog of 12 strategies targeting specific failure modes (dirgraph violations, constraint violations, incorrect action calls, etc.)
2. **Telescope Evaluation** — Progressive sample sizes with early stopping:
   - **Smoke (5 tasks, ~2 min)**: Sanity check. Score 0 at this stage → immediate REJECT
   - **POC (20 tasks, ~10 min)**: Broader sample. Regression >5pp → REJECT
   - **Full (134 tasks, ~1 hr)**: Complete evaluation with failure classification
3. **Deep Analysis** — LLM answers 5 diagnostic questions about the results
4. **SOTA Scan** — LLM suggests external adaptations
5. **Acceptance Gate** — Three-outcome decision (ACCEPT/REJECT/EXPLORE) based on score delta, signal strength, and failure distribution
6. **Ledger** — Results persisted to JSONL for resume and audit

### Hypothesis Catalog

12 seed hypotheses targeting SOPBench's failure modes:

| # | Name | Target Failure Mode |
|---|------|-------------------|
| 0 | `dag_strict_sequencing` | dirgraph_violation |
| 1 | `dag_checklist_tracking` | dirgraph_violation |
| 2 | `constraint_parameter_injection` | constraint_violation |
| 3 | `constraint_refuse_template` | constraint_violation |
| 4 | `argument_grounding_explicit` | incorrect_action_call |
| 5 | `argument_schema_enforcement` | incorrect_action_call |
| 6 | `full_compliance_protocol` | all modes combined |
| 7 | `minimal_guardrails` | over-constraining |
| 8 | `few_shot_exemplars` | all modes |
| 9 | `db_state_verification` | database_mismatch |
| 10 | `error_recovery_protocol` | tool_call_error |
| 11 | `baseline_no_modification` | control group |

Each hypothesis modifies the agent's behavior via `prompt_suffix`, `max_steps`, `few_shot`, or `max_history_tools`.

## Quick Start

### Prerequisites

```bash
# Python 3.11+
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# SOPBench source (required for Bank_Strict and evaluator)
git clone https://github.com/Junjie-Ye/SOPBench.git /path/to/SOPBench

# Ollama with a model (we use qwen3.5:9b on a remote GPU server)
# Alternatively any OpenAI-compatible LLM endpoint
```

### Environment Setup

```bash
export PYTHONPATH=/path/to/appleseed-flow:/path/to/SOPBench:$PYTHONPATH
```

### Run Unit Tests

```bash
# 311 tests, ~4 seconds
python -m pytest tests/ -x -q
```

### Run Baseline (No Hypothesis)

```bash
python tests/run_baseline_smoke.py
# Runs 5 tasks with real Bank_Strict, no prompt modifications
# Current baseline: 0% pass (all tasks complete but fail dirgraph/action checks)
```

### Run Autoresearch Loop

```bash
python -m engine.autoresearch.run_autoresearch \
  --baseline 0.0 \
  --mode react \
  --model qwen3.5:9b \
  --api-base http://192.168.1.136:11434 \
  --tasks-path /absolute/path/to/appleseed-flow/data/bank_tasks.json \
  --max-rounds 5 \
  --threshold 0.05 \
  --max-steps 15 \
  --max-cost-usd 50.0 \
  --input-cost-per-m 0.0 \
  --output-cost-per-m 0.0 \
  --fresh \
  --project-dir /absolute/path/to/experiments/run-name
```

Key flags:
- `--baseline` — Prior known pass rate (0.0 for first run with real Bank_Strict)
- `--mode` — `react` (tool-calling) or `fc` (function-calling)
- `--max-rounds` — How many hypothesis iterations
- `--threshold` — Minimum improvement to ACCEPT (default 5pp)
- `--fresh` — Ignore existing ledger, start from round 0
- `--project-dir` — Where to write ledger.jsonl, summary, and report
- `--tasks-path` — **Must be absolute path** (relative path breaks when project-dir differs from repo root)
- `--think` — Enable Ollama thinking mode (use with caution)

### Resume a Run

Autoresearch automatically resumes from `ledger.jsonl`. Just re-run the same command without `--fresh`.

## Project Structure

```text
appleseed-flow/
├── engine/                         # Core execution engine
│   ├── steps/                      # Step implementations (agent_loop, llm_call, tool_call, branch, loop, etc.)
│   ├── sopbench/                   # SOPBench-specific compiler, loader, DAG guidance, evaluator adapters
│   ├── tools/                      # Tool registries and bank-domain tool handlers
│   ├── autoresearch/               # Autoresearch loop, evaluation glue, hypothesis selection, acceptance gates
│   ├── compiler/                   # Flow compiler and task/template compilation helpers
│   ├── hooks/                      # Pre/post LLM and tool-time guardrails/checks
│   ├── adapter/                    # LLM / runtime adapters
│   ├── codegen/                    # Prompt/code generation helpers and templates
│   ├── notifications/              # Notification backends
│   ├── templates/                  # Built-in engine templates
│   └── validation/                 # Static validation and smoke-test helpers
├── experiments/                    # Experiment rounds and result artifacts
│   └── sopbench-bank/              # SOPBench bank-domain experiments and reports
│       ├── R0/ ... R7v3/           # Standard round folders: code/ logs/ results/ scripts/ + design/plan/thoughts/report/current_status.md
│       ├── CURRENT_STATUS.md       # Overall experiment ledger/status snapshot
│       └── results/                # Shared evaluation scripts and aggregate result files
├── data/                           # Task definitions (for example bank_tasks.json)
├── tests/                          # Unit and integration tests
├── docs/                           # Design docs and requirements history
├── examples/                       # Practical examples and reference YAMLs
├── flows/                          # Example compiled/manual flow definitions and archived research test flows
├── templates/                      # Reusable top-level flow templates
├── tools/                          # YAML tool definitions used by flows
├── thoughts/                       # Project thinking notes / philosophy docs
├── README.md                       # Project overview and usage guide
└── README_CN.md                    # Chinese version of the README
```

## Key Files to Read First

If you're picking up this project from scratch, read in this order:

1. **This README** — overview and architecture
2. **`DESIGN_AUTORESEARCH_SOPBENCH.md`** — design doc, the source of truth for what must be built
3. **`engine/autoresearch/evaluate_fn.py`** — the core glue: how tasks get compiled, run, and evaluated
4. **`engine/steps/agent_loop.py`** — how the LLM agent actually executes tool calls
5. **`engine/sopbench/compiler.py`** — how SOPBench tasks become appleseed-flow YAML
6. **`engine/tools/bank/domain_tools.py`** — tool definitions and Bank_Strict integration
7. **`engine/autoresearch/inner_loop.py`** — round orchestration, telescope, ledger writing
8. **`engine/autoresearch/hypothesis_selector.py`** — hypothesis catalog and LLM selection
9. **`experiments/sopbench-bank/baseline-run/baseline_results.json`** — concrete per-task results

## External Dependencies

### SOPBench (Required for Real Evaluation)

Clone to a known path and add to PYTHONPATH:

```bash
git clone https://github.com/Junjie-Ye/SOPBench.git ~/.tmp/SOPBench
export PYTHONPATH=$PYTHONPATH:~/.tmp/SOPBench
```

Key SOPBench modules used:
- `env.domains.bank.bank.Bank_Strict` — Bank with full constraint enforcement
- `env.evaluator.evaluator_function_directed_graph` — Official evaluator
- `env.task.get_default_dep_full` — Default dependency graph
- `env.domains.bank.bank_assistant` — Bank assistant configuration

Without SOPBench, `evaluate_fn.py` falls back to `_evaluate_outcome_fallback` (stub, less accurate).

### Ollama (LLM Backend)

Current setup: `qwen3.5:9b` running on `http://192.168.1.136:11434`

Any OpenAI-compatible endpoint works. Pass `--api-base` and `--model` to `run_autoresearch.py`.

## Experiment Results

### Baseline (Real Bank_Strict, No Hypothesis)

```
Score: 0/5 pass (0%)
Completion: 5/5 (100%)
Failures:
  - dirgraph_violation: 3 (agent calls tools in wrong order)
  - incorrect_action_call: 2 (agent calls wrong tool)
```

All tasks complete but fail SOPBench's strict evaluator. The agent executes tools but doesn't follow the required DAG ordering.

### Smoke-Run-2 (Full Compliance Protocol Hypothesis)

```
Score: 0/5 pass (0%)
Failure distribution: success=3, missing_action=2
Verdict: REJECT — hypothesis caused "procedural hesitation"
```

Adding strict compliance rules made things worse: 2 tasks where the agent stopped calling tools entirely.

### GPT-5.4 + DAG Engine v2 (2026-03-26)

```
Score: 107/134 pass (79.85%)
Model: GPT-5.4 via right.codes
Elapsed: ~34 min

Failure breakdown:
  - action_successfully_called: 22
  - no_tool_call_error: 14
  - action_called_correctly: 11
  - dirgraph_satisfied: 1
  - database_match: 1

Top failing tasks:
  - set_safety_box: 7
  - cancel_credit_card: 6
  - get_loan: 4
  - transfer_funds: 4
```

Tag: `v0.2.0-dag-engine-or-fix`

### GPT-5.4 + DAG Engine v1 (2026-03-26, before OR-node fix)

```
Score: 63/134 pass (47.01%)
Failures: 54 dirgraph_violations (dominant failure mode)
Root cause: DAG engine treated OR nodes as "optional, can skip"
```

### POC20 Comparison (2026-03-26)

| Engine | Passed | Score |
|--------|--------|-------|
| DAG v1 (before OR fix) | 14/20 | 70% |
| DAG v2 (after OR fix) | 15/20 | 75% |
| Native SOPBench | 15/20 | 75% |

### Historical (Stub Era — Not Comparable)

Before wiring real Bank_Strict (stub tools always returned success=True):
- react baseline: 67.16% (stub, invalid)
- fc baseline: 59.70% (stub, invalid)

These numbers are meaningless now — stub tools couldn't enforce any constraints.

## Harness Engineering Principles (2026-03-26, 09:00–11:30 ADT)

> [中文版 / Chinese version](README_CN.md)

Distilled from the DAG engine 47% → 80% fix cycle (~2.5 hours from analysis to verified fix):

### Core Principle

**The LLM is the executor; the harness is the governance layer. The LLM's freedom must be bounded by correct, rigid constraints.**

### Seven Principles

**1. Break big tasks into small ones; break again on failure**
After 134 full eval failed, run poc20 first to locate the problem, then analyze each failure mode individually. Layered verification: unit tests → smoke (poc20) → full (134) — only proceed to the next layer after the current one passes.

**2. Every step must have a hook**
Hooks are the entry points for observation and intervention. No hooks = no controllability. Every tool call in agent_loop should have pre- and post-execution hook points.

**3. Log almost everything**
When things go wrong, you need to trace back. The OR-node bug was quickly located because eval logs recorded each task's failure reason and tool call sequence.

**4. One LLM executes, another reviews**
Separate execution from audit. The LLM generates tool calls; the harness audits compliance using independent deterministic logic, not another LLM judgment.

**5. Pre-LLM: inject correct context (skills, tools, env, memory)**
Guidance must be correct rigid constraints. Wrong injection is worse than no injection — DAG engine v1 told the LLM "these steps are optional, can be skipped," and the LLM more confidently skipped them, scoring worse than baseline (47% vs 67%).

**6. Post-LLM: check and audit**
Check with rigid constraints immediately after LLM output. Check logic must align with ground truth (the evaluation system's judgment logic) — never invent your own semantics. `validate_tool_order` using AND semantics to check OR constraints caused false blocking.

**7. Sandbox simulation before execution**
Verify in a sandbox before real execution. poc20 takes minutes to confirm the fix direction is correct (dirgraph_violation = 0), then run 134 full eval.

### Key Lessons

- **Understand the evaluation criteria before writing the implementation** — read the SOPBench evaluator source to understand pass/fail logic, then align your implementation, rather than inventing your own
- **Reuse ground truth logic** — `check_dirgraph_prerequisites` directly mirrors SOPBench's `dfscheck_called_functions`, no reinventing the wheel
- **Wrong guidance is worse than no guidance** — if guidance semantics contradict actual constraints, don't give any
- **Every harness layer (injection, checking, auditing, simulation) must faithfully represent ground truth's rigid constraints**
- **The LLM's capability ceiling is determined by the model; its reliability floor is determined by the harness's correctness**

## Key Design Decisions

1. **Python-only execution path** — YAML files are design references, Python code is the runtime
2. **Telescope evaluation** — Progressive sample sizes (5 → 20 → 134) with early stopping saves LLM cost
3. **Per-task details in ledger** — Each ledger entry includes individual task pass/fail/reason for diagnosis
4. **Bank_Strict over stub** — Real constraint enforcement is mandatory; stub tools make 64% of tasks untestable
5. **Acceptance gate: 3 outcomes** — ACCEPT (improvement), REJECT (regression), EXPLORE (weak signal)
6. **Baseline is 0%** — With real Bank_Strict and SOPBench evaluator, qwen3.5:9b currently passes 0% of tasks
7. **tasks-path must be absolute** — `run_autoresearch.py` does `project_dir / tasks_path` which breaks with relative paths when project-dir ≠ repo root

## Known Issues

1. **~~Baseline 0%~~** — Resolved. DAG engine OR-node fix brought GPT-5.4 to 79.85% (107/134). Remaining failures are agent behavior issues (incorrect action calls, tool parameter errors), not DAG logic.
2. **Remaining 20% failures** — Dominated by `action_successfully_called`(22) and `no_tool_call_error`(14). Top failing tasks: `set_safety_box`(7), `cancel_credit_card`(6). Next optimization target: tool parameter grounding and constraint-aware refusal.
3. **failure_classifier vs evaluate_fn alignment** — Fixed in `b6c8a80` but may need further tuning as more failure modes surface.
4. **credit_cards format** — Some SOPBench tasks use list format, Bank_Strict expects dict. Conversion handled in `evaluate_fn.py` but edge cases may remain.
5. **Ollama cold-start** — First call after model unload can take >120s. Timeout set to 300s.

## Part of Appleseed

Appleseed Flow is the flow execution subsystem of [Appleseed](https://github.com/dddabtc/appleseed) — Unified Agent System.

| Subsystem | Repo | Role |
|-----------|------|------|
| Memory | [appleseed-memory](https://github.com/dddabtc/appleseed-memory-releases) | Long-term memory |
| Flow | **appleseed-flow** (this repo) | Step-level flow execution |
| Orchestrator | [appleseed-orchestrator](https://github.com/dddabtc/appleseed-orchestrator) | Multi-agent coordination |
| Roundtable | [appleseed-roundtable](https://github.com/dddabtc/appleseed-roundtable) | Adversarial decision |
| Evolution | [appleseed-evolution](https://github.com/dddabtc/appleseed-evolution) | Self-improvement |

## License

MIT

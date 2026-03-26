# Atlas Flow

Step-level flow execution engine for AI agents — making LLMs follow fixed procedures (SOPs) reliably.

## Problem

LLMs are probabilistic. Procedures are deterministic. When you need an AI agent to follow a fixed sequence of steps (SOP, workflow, pipeline), current approaches either:

- **Prompt-only**: unreliable — skips steps, wrong order, hallucinated steps
- **Hard-coded DAG**: reliable but inflexible — new workflow = new code

Atlas Flow sits in between: **define flows declaratively, execute them deterministically, let LLMs handle each step's intelligence.**

## Current Focus: SOPBench Bank Domain — DAG Engine + Harness Engineering

Latest result: **107/134 = 79.85%** on GPT-5.4 (tag `v0.2.0-dag-engine-or-fix`).

The DAG engine correctly enforces SOPBench's directed action graph prerequisites at two layers:
- **Pre-LLM**: `format_step_guidance` injects correct ordering constraints into the prompt
- **Post-LLM**: `check_dirgraph_prerequisites` blocks out-of-order tool calls at runtime

Both layers mirror SOPBench's `dfscheck_called_functions` logic (AND = all children, OR = at least one).

Next target: reducing the remaining 27 failures (agent behavior — tool parameter errors, incorrect action calls).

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
  │     │     ├── compiler.py         ← SOPBench task → atlas-flow YAML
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
export PYTHONPATH=/path/to/atlas-flow:/path/to/SOPBench:$PYTHONPATH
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
  --tasks-path /absolute/path/to/atlas-flow/data/bank_tasks.json \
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

## Repository Structure

```
atlas-flow/
├── engine/                          # Core engine
│   ├── runner.py                    # FlowRunner — executes compiled flows
│   ├── schema.py                    # Flow schema validation
│   ├── state.py                     # Execution state management
│   ├── persistence.py               # State persistence
│   ├── llm_ollama.py               # Ollama LLM adapter
│   ├── llm_mock.py                 # Mock LLM for testing
│   ├── budget.py                   # Token budget tracking
│   ├── errors.py                   # Error types
│   │
│   ├── steps/                      # 11 step types
│   │   ├── agent_loop.py           # ★ LLM-driven tool selection loop
│   │   ├── llm_call.py             # Single LLM call
│   │   ├── tool_call.py            # Direct tool execution
│   │   ├── branch.py               # Conditional branching
│   │   ├── loop.py                 # Iteration
│   │   ├── parallel.py             # Parallel execution
│   │   ├── subflow.py              # Sub-flow invocation
│   │   ├── checkpoint.py           # State checkpointing
│   │   ├── human_gate.py           # Human approval gate
│   │   ├── transform.py            # Data transformation
│   │   └── noop.py                 # No-op placeholder
│   │
│   ├── autoresearch/               # ★ Autoresearch subsystem
│   │   ├── run_autoresearch.py     # CLI entry point
│   │   ├── inner_loop.py           # Round orchestration + ledger
│   │   ├── evaluate_fn.py          # ★ SOPBench ↔ atlas-flow glue
│   │   ├── hypothesis_selector.py  # LLM-guided hypothesis selection
│   │   ├── acceptance_gates.py     # ACCEPT/REJECT/EXPLORE logic
│   │   ├── failure_classifier.py   # Failure categorization
│   │   └── llm_utils.py            # LLM call helpers + pricing
│   │
│   ├── sopbench/                   # SOPBench adapter
│   │   ├── compiler.py             # ★ Task → atlas-flow YAML compilation
│   │   ├── loader.py               # Task JSON loading
│   │   ├── bank_tools.py           # Bank tool definitions
│   │   └── cli.py                  # Direct SOPBench CLI (debug only)
│   │
│   ├── tools/bank/                 # Bank domain tools
│   │   ├── domain_tools.py         # ★ Tool handlers (stub + Bank_Strict)
│   │   ├── file_reader.py          # File reading tool
│   │   ├── file_writer.py          # File writing tool
│   │   └── shell_exec.py           # Shell execution tool
│   │
│   ├── compiler/                   # Flow compiler
│   │   ├── compiler.py             # YAML → executable flow
│   │   ├── bank_sop.py             # Bank SOP compilation
│   │   ├── bank_task_loader.py     # Task loading
│   │   └── template_matcher.py     # Template matching
│   │
│   ├── hooks/                      # Execution hooks
│   │   ├── doom_loop.py            # Infinite loop detection
│   │   ├── token_budget_check.py   # Token budget enforcement
│   │   ├── output_guardrail.py     # Output validation
│   │   └── validate_schema.py      # Schema validation
│   │
│   ├── templates/                  # YAML template rendering
│   ├── notifications/              # Telegram, webhook, stdout
│   └── validation/                 # Static analysis, dry-run, smoke test
│
├── tests/                          # 311 tests
│   ├── test_evaluate_fn.py         # evaluate_fn unit tests
│   ├── test_inner_loop.py          # InnerLoop tests
│   ├── test_hypothesis_selector.py # Hypothesis selection tests
│   ├── test_acceptance_gates.py    # Gate logic tests
│   ├── test_failure_classifier.py  # Classifier tests
│   ├── test_e2e_single_task.py     # End-to-end single task test
│   ├── run_baseline_smoke.py       # Baseline runner (no hypothesis)
│   └── ...                         # 16 more test files
│
├── data/
│   └── bank_tasks.json             # 134 SOPBench bank task variants (~1MB)
│
├── experiments/sopbench-bank/       # ★ Experiment results
│   ├── baseline-run/               # Baseline (0% with real Bank_Strict)
│   ├── smoke-run-1/                # First smoke (2 timeouts)
│   ├── smoke-run-2/                # Second smoke (0% pass, 3/5 structural success)
│   ├── autoresearch-run-1/         # Multi-round optimization (in progress)
│   ├── DESIGN.md                   # Experiment design
│   ├── SMOKE_TEST_PLAN.md          # Smoke test plan
│   └── *.md                        # Various status/results docs
│
├── docs/                           # Architecture docs
│   ├── DESIGN.md                   # Current design
│   ├── DESIGN-v0.0.1.md           # v0.0.1 design
│   ├── DESIGN-v0.0.2.md           # v0.0.2 design
│   └── ORIGINAL-REQUIREMENTS.md    # Original requirements
│
├── examples/practical-autoresearch/ # YAML design references (not executed)
│   ├── autoresearch-loop.yaml
│   ├── autoresearch-round-template.yaml
│   └── autoresearch-telescope.yaml
│
├── DESIGN_AUTORESEARCH_SOPBENCH.md  # ★ Autoresearch design doc (source of truth)
├── .github/workflows/ci.yml        # CI: Python 3.11/3.12/3.13
├── requirements.txt
└── run_autoresearch.sh              # Shell wrapper
```

## Key Files to Read First

If you're picking up this project from scratch, read in this order:

1. **This README** — overview and architecture
2. **`DESIGN_AUTORESEARCH_SOPBENCH.md`** — design doc, the source of truth for what must be built
3. **`engine/autoresearch/evaluate_fn.py`** — the core glue: how tasks get compiled, run, and evaluated
4. **`engine/steps/agent_loop.py`** — how the LLM agent actually executes tool calls
5. **`engine/sopbench/compiler.py`** — how SOPBench tasks become atlas-flow YAML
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

## Harness Engineering Principles (2026-03-26 实战总结, 09:00–11:30 ADT)

从 DAG engine 47% → 80% 的修复过程中提炼的 agent harness 工程方法论（约 2.5 小时完成分析、修复、验证全流程）：

### 核心原则

**LLM 是执行者，harness 是治理层。LLM 的自由度必须被正确的刚性约束框住。**

### 七条原则

**1. 大任务拆小任务，失败了再拆**
134 full eval 失败后先跑 poc20 定位问题，再逐个分析 failure mode。分层验证：单元测试 → smoke(poc20) → full(134)，每层过了再进下一层。

**2. 每一步都有 hook**
hook 是观测和干预的入口。没有 hook 就没有可控性。agent_loop 里每次 tool call 前后都应该有 hook 点。

**3. 日志记录几乎所有东西**
出了问题能回溯。能快速定位 OR 节点问题，靠的是 eval 日志里记录了每个 task 的 failure reason 和 tool call sequence。

**4. 一个 LLM 干活，另一个 review**
执行和审计分离。LLM 生成 tool call，harness 用独立的确定性逻辑审计 call 是否合规，不依赖 LLM 判断。

**5. 调 LLM 前：注入正确的上下文（skill, tools, env, memory）**
guidance 必须是正确的刚性条件。错误的注入比不注入更差 — DAG engine v1 告诉 LLM "这些步骤是 optional，可以跳过"，LLM 更自信地犯错，结果比 baseline 还差（47% vs 67%）。

**6. 调 LLM 后：检查和审计**
LLM 输出后立即用刚性条件检查。check 逻辑必须对齐 ground truth（评测系统的判定逻辑），不能自己发明语义。`validate_tool_order` 用 AND 语义检查 OR 约束导致误拦就是反例。

**7. 沙箱模拟，验证后再执行**
在真正执行前先在沙箱里跑一遍验证。poc20 几分钟跑完验证方向正确（dirgraph_violation = 0），确认后再跑 134 full eval。

### 关键教训

- **先理解评判标准，再写实现** — 先读 SOPBench evaluator 源码搞清楚 pass/fail 判定逻辑，再让实现对齐，而不是自己发明一套
- **复用 ground truth 的逻辑** — `check_dirgraph_prerequisites` 直接镜像 SOPBench 的 `dfscheck_called_functions`，不重新造轮子
- **错误的引导比没有引导更差** — 如果 guidance 的语义跟实际约束相反，不如不给
- **harness 的每一层（注入、检查、审计、模拟）都必须忠实于 ground truth 的刚性约束**
- **LLM 的能力上限由模型决定，但可靠性下限由 harness 的正确性决定**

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

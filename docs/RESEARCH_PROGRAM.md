# Research Program: Appleseed Flow

## Goal
Build a minimal execution engine that makes LLM agents follow fixed multi-step procedures (SOPs) with >95% step compliance rate.

## Research Question
What minimal execution engine design makes LLM agents follow SOPs with >95% step compliance, without sacrificing the LLM's intelligence at each step?

## Success Metric
- **Primary metric:** Flow Compliance Rate (FCR) — percentage of flows where all steps execute in correct order, no steps skipped, no hallucinated steps
- **Acceptance threshold:** FCR ≥ 95% on test suite of 50+ flows
- **Secondary metrics / guardrails:**
  - Step Completion Rate (SCR): % of individual steps that complete successfully
  - Order Compliance Rate (OCR): % of flows with correct step ordering
  - Skip Rate (SR): % of steps skipped (lower is better, target <2%)
  - Hallucinated Step Rate (HSR): % of executed actions not in the flow definition (target <1%)
  - Step Latency: time per step (guardrail: <30s per step for simple tasks)
  - Recovery Rate: % of failed steps that successfully retry

## Constraints
- LLM-agnostic: must work with any model via standard API
- Flow definitions in YAML (human-readable, version-controllable)
- Stateless execution engine (state persisted externally)
- No vendor lock-in (no LangChain/LangGraph dependency)
- Must integrate with appleseed-orchestrator

## Baseline
- **Current baseline:** Prompt-only SOP execution (system prompt with numbered steps)
- **Dataset:** Custom test suite of 20 flows across 4 domains (customer support, data processing, code review, incident response)
- **Known failure modes of prompt-only:**
  - Step skipping (especially steps 3-5 in 7+ step flows)
  - Order violations (LLM "optimizes" by reordering)
  - Hallucinated steps (LLM adds steps not in SOP)
  - Early termination (LLM declares "done" before all steps complete)
  - State confusion (LLM loses track of which step it's on)

## Competitive Analysis

### LangGraph
- Graph-based state machine for LLM workflows
- Nodes = functions, edges = transitions, conditional routing
- **Strengths:** Mature ecosystem, good debugging (LangSmith), state persistence via checkpointing
- **Weaknesses:** Heavy dependency on LangChain, Python-only, graph definition requires code, not declarative YAML
- **Key insight:** Proves state-machine approach works for LLM flow control

### Temporal.io
- Durable execution engine with deterministic replay
- Workflows survive process crashes, network failures
- **Strengths:** Battle-tested durability, automatic retry, state persistence, language-agnostic
- **Weaknesses:** Heavy infrastructure (server + workers), not designed for LLM-specific patterns, overkill for simple flows
- **Key insight:** "Deterministic execution unlocks durability" — separate deterministic control flow from non-deterministic LLM calls

### Prefect / Airflow
- DAG-based task orchestration
- **Strengths:** Mature scheduling, monitoring, retry logic
- **Weaknesses:** Designed for data pipelines not interactive agent flows, no concept of LLM-as-step-executor
- **Key insight:** DAG model is too rigid; flows need conditional branching based on LLM output

### SOP-Bench (arXiv:2506.08119)
- Benchmark of 2000+ tasks from expert-authored SOPs across 12 business domains
- **Key finding:** Significant gaps in LLM capability for complex, long-horizon workflows adhering strictly to SOPs
- **Key insight:** The problem is real and measured — LLMs fail at SOP compliance especially with long procedures, conditional branches, and domain-specific constraints
- **Implication for appleseed-flow:** Our eval should cover similar dimensions (long flows, conditionals, domain variety)

### CrewAI Flows
- Event-driven workflow orchestration mixing rules, functions, LLM calls, and multi-agent crews
- **Strengths:** Clean Python API, `@start`/`@listen` decorators, structured state
- **Weaknesses:** Tightly coupled to CrewAI ecosystem, Python-only, flow definition in code not YAML

### AutoGen
- Microsoft's multi-agent conversation framework
- Conversation-based flow control (agents talk to each other)
- **Weaknesses:** Flow control is implicit in conversation patterns, hard to enforce strict step ordering

### Gap Analysis
No existing system provides: **declarative YAML flow definition + deterministic step-level execution + LLM-agnostic step execution + lightweight (no infrastructure) + built-in compliance metrics**. This is the appleseed-flow opportunity.

## Hypotheses

### H1: Explicit State Machine
An explicit state machine (current_step pointer + transition rules) will achieve >95% FCR vs ~60-70% for prompt-only approaches.

### H2: Step Isolation
Isolating each step into a separate LLM call (with only that step's context) prevents step skipping and hallucinated steps better than giving the full SOP in one prompt.

### H3: Validation Gates
Adding output validation between steps (schema checks, required fields) catches failures before they cascade.

### H4: Minimal Context Window
Providing only current-step + relevant-prior-output (not full history) reduces confusion in long flows.

### H5: Declarative > Imperative
YAML flow definitions with a generic executor outperform hand-coded flow logic in terms of maintainability and compliance rate.

## Round Plan

### R0 (this round): Research Program + Competitive Analysis + Initial Design
- Literature review, competitive landscape
- Research program document
- Initial DESIGN.md
- Eval methodology definition

### R1: Baseline Measurement
- Implement prompt-only baseline
- Create test flow suite (20 flows, 4 domains)
- Measure FCR/SCR/OCR/SR/HSR for baseline
- Establish noise band

### R2: Core Engine MVP
- Implement YAML flow parser
- Implement state machine executor
- Implement step-isolated LLM calls
- Measure vs baseline

### R3: Validation & Recovery
- Add output validation gates
- Add retry/recovery logic
- Add conditional branching
- Measure improvement

### R4: Context Optimization
- Test minimal context window (H4)
- Test step summarization strategies
- Optimize prompt templates per step type
- Performance benchmarking

### R5: Integration & Hardening
- Integration with appleseed-orchestrator
- Error taxonomy and handling
- Documentation
- Final eval on expanded test suite (50+ flows)

## Known Dead Ends
- (none yet)

## Acceptance Gate
- **Local validation:** FCR ≥ baseline + 5pp on test suite
- **Strong confirmation:** FCR ≥ 95% on held-out flows (not used during development)
- **Regression rule:** Reject if any domain slice drops >3pp vs previous accepted round
- **Instability rule:** Reject if FCR varies >5pp across 3 reruns

## Plateau Rule
- If 2 consecutive rounds show <2pp improvement, re-evaluate approach or expand test suite

## Budget
- Time: 2 weeks (5 rounds)
- Compute: Local + API calls (estimated $50 total)
- API: OpenAI/Anthropic/local models

## Reporting Cadence
- Per round: ledger entry + round analysis
- Plateau / target reached: summary report

## Resume Instructions
If the loop is interrupted:
1. Read `CURRENT_STATUS.md`
2. Read `research/ledger.jsonl`
3. Resume from the highest-priority unfinished experiment

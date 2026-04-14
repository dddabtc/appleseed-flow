# AutoHarness × appleseed-flow: Research Note

Paper: **AutoHarness: Improving LLM Agents by Automatically Synthesizing a Code Harness**
arXiv: https://arxiv.org/abs/2603.03329
Source: WeChat original, 河楠的杂货铺 (2026-03-27)

## Executive summary

AutoHarness shows that 78% of LLM agent failures on structured tasks (like chess) are caused by **violating hard environment constraints**, not by poor strategy. The fix: have the LLM **synthesize code that constrains itself** — a harness layer that sits between the model and the environment. The headline result: Gemini-2.5-Flash + synthesized harness beats Gemini-2.5-Pro, and a pure code policy (zero LLM at inference) outperforms GPT-5.2-High (0.870 vs 0.844 reward, $640 vs ~$0).

## 1. Problem: The Constraint Satisfaction Bottleneck

AutoHarness focuses on **action applicability**: the agent proposes actions the environment does not permit.

Key insight: 78% of Gemini-2.5-Flash chess losses on Kaggle GameArena were due to illegal moves, not strategic errors. The bottleneck is "interface correctness under constraints" — the model has a fuzzy internal understanding of rules, but the environment expects exact symbolic contracts.

Why raw LLMs fail:
- Legal action spaces are brittle and state-dependent
- Observations are text, not structured APIs
- Small formatting/rule mistakes are catastrophic
- Environment feedback is sparse and harsh

## 2. Method: Code-As-Harness

The core idea is to have the LLM synthesize Python functions like `propose_action(obs)` and `is_legal_action(obs, action)`, then iteratively improve them from failure traces.

### Search components

| Component | Role |
|-----------|------|
| **Refiner** | Base LLM (Gemini-2.5-Flash) as code mutation operator |
| **Critic** | Environment execution feedback — collects illegal actions, errors, crash traces |
| **Evaluator** | Computes heuristic quality via parallel rollouts (10 environments, max 1000 steps) |
| **Search** | Tree search + Thompson sampling — balances exploring new code variants vs refining working programs |

### Iteration counts
- Legality harness: average **14.5 iterations**, 19/32 games solved in <10
- Full code policy: average **89.4 iterations**, budget up to 256

## 3. Three Harness Modes

| Mode | Description | LLM needed at inference |
|------|-------------|------------------------|
| **Action Filter** | Harness generates legal actions, LLM chooses | Yes |
| **Action Verifier** (main) | LLM proposes, harness checks, reject/retry if illegal | Yes |
| **Harness-as-Policy** | Pure code, no LLM | **No** — zero tokens |

The verifier mode is the most directly reusable pattern for existing agent systems. The policy mode is the most cost-efficient for stable workflows.

## 4. Key Results

### Legality
- 78% → **100% legal action rate** across all 145 TextArena games
- 145/145 games achieved perfect legality

### 2P Games (16 games, 40 matches each)
- AutoHarness (Flash+harness) vs Gemini-2.5-Pro: **56.3% win rate** (9/16 games)
- AutoHarness vs vanilla Flash: **64.8% win rate** (12/16 games)

### 1P Games (16 games, 20 matches each)
| Method | Avg Reward | Inference Cost |
|--------|-----------|----------------|
| Harness-as-Policy | **0.870** | ≈$0 |
| GPT-5.2-High | 0.844 | ~$640 |
| AutoHarness (Flash+harness) | 0.745 | moderate |
| Gemini-2.5-Pro | 0.707 | moderate |
| GPT-5.2 | 0.635 | moderate |

## 5. Limitations

1. **Per-environment synthesis** — no generalization across tasks
2. **Free-form text excluded** — doesn't work for open-ended dialogue (9 excluded games: Mafia, Codenames, etc.)
3. **2P code policies not shown** — needs opponent modeling/search
4. **No full world model** — legality checking, not state simulation
5. **Cost scales for full policies** — 89.4 iterations vs 14.5 for legality

## 6. Connection to appleseed-flow

### Current appleseed-flow pattern

```
inject → call LLM → audit → reject/retry
```

This is exactly the **Harness-as-Action-Verifier** mode from the paper. We already have this pattern.

### What AutoHarness adds

The paper's contribution isn't the verifier pattern (we have that). It's that **the verifier is synthesized as code from failures**, not manually written or LLM-based.

Current appleseed-flow audits:
- DAG prerequisite checks (deterministic ✓)
- Constraint tree evaluation (deterministic ✓)
- Business rule enforcement (mixed ✓)
- LLM-based quality judgment (often slow/uncertain ✗)

What AutoHarness suggests:
- Synthesize **narrow symbolic validators** from failure traces
- Use those validators as first-class, reusable artifacts
- Compile lessons into code instead of changing prompts

### Where the analogy holds best in appleseed-flow

| appleseed-flow audit type | AutoHarness fit |
|----------------------|-----------------|
| tool-call argument validation | **Strong fit** — schema check, exactly like legality |
| SQL/query syntax validation | **Strong fit** — structured, deterministic |
| API precondition checks | **Strong fit** — state-machine legality |
| Side-effect guards | **Strong fit** — check before external action |
| Business rule enforcement | **Medium fit** — some rules are codifiable |
| LLM-based answer quality | **Weak fit** — semantic, hard to synthesize code for |

The best candidates for code-synthesized validators are the **deterministic, schema-constrained, tool-use** parts of appleseed-flow.

### 3 transferable ideas

1. **Synthesize validators from failures** — when a tool call fails repeatedly, ask the LLM to write a `is_valid_tool_call(args)` checker from the failure traces
2. **Verifier code as first-class artifact** — save and version the synthesized validators, treat them as important as the flow YAML itself
3. **Distill high-volume stable flows into code** — if a narrow workflow succeeds repeatedly, compile the common path into deterministic Python, escalate to LLM only for edge cases

## 7. Concrete A/B Experiment: Synthesized Verifier vs Prompt-Only Retry

### Goal
Measure whether a synthesized code verifier improves success rate, latency, and cost for a repeated structured workflow in appleseed-flow.

### Candidate workflow
Pick one high-volume appleseed-flow task with:
- Clear legality constraints (tool-call argument validation is ideal)
- Machine-checkable outcomes
- Enough traffic to measure (>50 task runs)

Best candidate: **tool-call construction for a high-volume tool with frequent reject/retry**

### Control arm (current)
```
inject constraints → call LLM → audit with existing checker → if invalid → retry with prompt feedback
```

### Treatment arm (AutoHarness-inspired)
```
inject constraints → call LLM → run synthesized verifier → if rejected → retry with verifier-produced reason
→ periodically refine verifier from false positives/negatives
```

The key difference: the treatment arm uses a **synthesized code validator** instead of (or in addition to) the LLM-based audit.

### How to synthesize the verifier
1. Collect 20-50 recent failure traces from the candidate workflow
2. Feed them to the Refiner LLM with: "Write a function `is_valid_X(args)` that rejects the specific failure cases and accepts correct cases"
3. Run the function against all collected traces
4. If false positives/negatives, refine with feedback
5. Repeat until convergence (usually 3-5 iterations for a simple validator)

### Metrics

**Primary:**
- First-pass validity rate (actions accepted on first try)
- Overall task success rate
- External action rejection rate (downstream failures)

**Secondary:**
- Retries per successful task
- p50/p95 latency
- Token cost per successful task
- Rate of harmful/policy-violating attempted actions

**Diagnostics:**
- Verifier precision/recall against actual downstream failures
- False positive rate (good actions rejected)
- False negative rate (bad actions accepted)

### What a strong result looks like

A good result would show:
- First-pass validity rate ↑15-30%
- Retries per task ↓40-60%
- Token cost ↓30-50%
- No increase in false rejection of valid outputs
- Verifier runs in <5ms (vs ~200ms for LLM audit)

### Follow-up: Harness-as-Policy for stable flows

If the verifier works well, the next experiment is:
- For a narrow, repeated workflow, synthesize a deterministic code planner
- Handle the common case with pure code
- Escalate to LLM only on uncertain branches
- Measure: can we compile 60%+ of a workflow out of the model loop?

### Implementation in appleseed-flow

Changes needed:
1. Add a `synth_verifier` step type to the engine
2. The step: loads failure traces → feeds to LLM → gets back Python code → runs it → validates against test set
3. If valid, save the verifier as a reusable artifact
4. Wire it into the agent loop as an optional pre-audit stage
5. Log metrics comparing verifier-based vs prompt-based audit

### Cost estimate
- Synthesis: ~50 LLM calls × ~500 tokens = ~25k tokens ($0.075 with GPT-5.4)
- After synthesis: near-zero per execution
- Compared to LLM audit: ~200 tokens/call × 100 calls = ~20k tokens/session ($0.06/session)
- Savings over time: verifier is amortized across all future runs

## 8. Recommendations

### Short term (next experiment)
1. Run the A/B test on a single tool-call workflow
2. Measure the metrics above
3. If positive, expand to 3-5 workflows

### Medium term
1. Add synthesized verifier support as a first-class step type in appleseed-flow
2. Build a verifier library — versioned, tested, per-workflow
3. Add a verifier refinement loop (feedback → code update → retest)

### Long term
1. Explore harness-as-policy for stable flows
2. Distill successful patterns back into flow YAML templates
3. Build a "compile appleseed-flow to pure code" pipeline for the common case
4. Test 2P-style scenarios where opponent modeling matters

## References

- Paper: https://arxiv.org/abs/2603.03329
- TextArena: https://github.com/LeonGuertler/TextArena
- Related: appleseed-flow agent_loop pattern, engine/steps/agent_loop.py
- Related: appleseed-flow DAG engine, engine/sopbench/dag_engine.py

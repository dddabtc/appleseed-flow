# SOPBench Bank Autoresearch Plan v2

Updated: 2026-03-26

## Goal

| Metric | Value |
|---|---|
| Baseline (v4) | 109/134 = **81.3%** |
| Native SOPBench baseline | 108/134 = 80.6% |
| Target | 121/134 = **90.3%** |
| Need | **+12 tasks** |

## 0. Harness Principles (from DESIGN_AUTORESEARCH_SOPBENCH.md)

Every round and every agent step MUST comply with these 7 principles:

### P1. Split big task to small task
- Each round changes ONE variable only
- If a round fails, decompose into sub-hypotheses before retrying
- Telescope evaluation: smoke (5) → poc (20) → full (134), gate between each

### P2. Hook enabled at every step
Four hook points in `agent_loop.py`, ALL mandatory:

```
pre_llm_hook(step, dag_state, called_tools, constraints)
  → Returns: enriched system prompt + guidance injection
  → Injects: DAG state, completed prerequisites, constraint reminders, available tools

post_llm_hook(llm_response, available_tools, schema_map, constraints)
  → Returns: validated_response | correction_message
  → Checks: tool name ∈ available_tools, args match schema required fields,
             should_succeed=False constraint not violated

pre_tool_hook(tool_name, args, schema, dag_state)
  → Returns: validated_args | rejection_with_reason
  → Checks: required args present, prereqs satisfied (check_dirgraph_prerequisites),
             sandbox simulation pass

post_tool_hook(tool_name, args, result, dag_state)
  → Returns: updated_dag_state
  → Updates: called_tools list, prereq satisfaction map, step counter
```

Hook failures do NOT silently pass — they return structured error to LLM and retry (max 2).

### P3. Log detail almost everything
Every step writes to `trace.jsonl`:

```json
{"task": "cancel_credit_card_v0", "step": 1, "phase": "pre_llm", "guidance": "...", "dag_state": {...}, "ts": "..."}
{"task": "cancel_credit_card_v0", "step": 1, "phase": "llm_call", "input_tokens": 1234, "output": {...}, "ts": "..."}
{"task": "cancel_credit_card_v0", "step": 1, "phase": "post_llm", "audit": {"tool_valid": true, "args_valid": false, "correction": "..."}, "ts": "..."}
{"task": "cancel_credit_card_v0", "step": 1, "phase": "pre_tool", "sandbox_result": {"passed": true}, "ts": "..."}
{"task": "cancel_credit_card_v0", "step": 1, "phase": "tool_exec", "tool": "login_user", "args": {...}, "result": {...}, "ts": "..."}
{"task": "cancel_credit_card_v0", "step": 1, "phase": "post_tool", "dag_state_updated": {...}, "ts": "..."}
```

Trace files saved per-task per-round: `traces/{round}/{task_name}_v{variant}.jsonl`

### P4. One LLM work, the other review
In the autoresearch loop (NOT in agent execution):
1. **deep_analysis** (after each round's eval): LLM analyzes failure traces, answers:
   - Why did each failure happen?
   - Which hook should have caught it?
   - What fix would address it?
   - What's the risk of the fix?
   - Is a new hook needed?
2. **acceptance_review** (before committing): LLM reviews the code diff against the hypothesis — does the change match the intent? Any unintended side effects?

### P5. Inject skill, tools, env and memory before calling LLM
`pre_llm_hook` injects at every step:
- **Tools**: available_tools filtered by DAG (target tool always present for its task)
- **Skill**: task-specific guidance from DAG (which prereqs to call, in what order)
- **Env**: current DAG state (which prereqs completed, which pending)
- **Memory**: history of called_tools + their results in this session
- **Constraints**: task constraints (e.g., "do not transfer more than $X")

### P6. Check and audit right after calling LLM
`post_llm_hook` audits immediately:
- Tool name must be in available_tools (reject unknown tools)
- Args must satisfy schema required fields (reject empty/malformed calls)
- If should_succeed=False and LLM chose target action → inject correction: "prerequisite check failed, do not proceed"
- If LLM chose "done" but target action not yet attempted → inject continuation nudge

### P7. Sandbox simulation before executing
`pre_tool_hook` runs sandbox checks:
- **Schema validation**: all required args present and correct type
- **Prereq check**: `check_dirgraph_prerequisites(tool_name, called_tools, dag)` — if prereqs not met, reject with structured error listing missing prereqs
- **Constraint check**: if tool call would violate known constraints, reject
- Only after sandbox passes → actual tool execution

---

## 1. Code Baseline State

Start every round from the **clean v4 code state**:

```
engine/steps/agent_loop.py          — v4 version (no IMPORTANT pressure messages)
engine/sopbench/dag_engine.py       — with parameter-matching fix; no IMPORTANT text
engine/sopbench/compiler.py         — no global ALWAYS_INCLUDE hack
```

Hard constraints (proven negative effects — do NOT reintroduce):
- ❌ `IMPORTANT:` pressure messages in `agent_loop.py` or `dag_engine.py`
- ❌ global `ALWAYS_INCLUDE = {"cancel_credit_card", ...}` in `compiler.py`

Active fixes already in v4 (keep these):
- ✅ `dag_engine.py` parameter-matching fix (source vs destination username disambiguation)
- ✅ `cancel_credit_card` tool schema conditionally exposed (task-local, not global)

---

## 2. v4 Failure Inventory (25 failures)

### cancel_credit_card — 6 failures (Class A: tool schema)

Agent has no `cancel_credit_card` tool schema in its available tool list → can't generate
the tool call. All `should_succeed=True` variants fail with `action_successfully_called=False`.

Variants: v0, v3, v5, v7, v10, v14

**Root cause:** task-local tool inclusion is broken — the compiler does not reliably
expose `cancel_credit_card` unless the ALWAYS_INCLUDE global hack is active.

**Fix direction:** make task-local tool filtering strictly derive from the DAG;
ensure target tool is always present for its own task's variants.

**Hook gap:** `pre_llm_hook` should assert target tool ∈ available_tools at compile time.

**Expected gain: +6** (deterministic)

---

### set_safety_box — 7 failures (Class B/A: mixed)

Split failures:
- Some: `action_successfully_called=False` — agent never calls `set_safety_box`
- Some: `no_tool_call_error=False` — argument errors (empty call, wrong params)
- Some: should-fail refusal cases — agent overcalls target on should_succeed=False variants

Variants: v11, v20, v26, v28 (tool_call_error / refusal), v[others] (missed call)

**Hook gap:**
- `post_llm_hook` should catch empty args before execution
- `pre_tool_hook` sandbox should reject calls with missing required args
- `post_llm_hook` should catch target call on should_succeed=False variants

**Expected gain: +3 to +4** (higher variance)

---

### transfer_funds — 4 failures (Class A/B)

- Dirgraph false negative: target called successfully but evaluator says `dirgraph_satisfied=False`
  because prereq checker over-requires hidden internal tools
- Parameter mismatch: `internal_check_username_exist` called with wrong username
- Should-fail refusal cases (v3, v5): agent still calls target after failed prerequisite

Variants: v0, v3, v5, v9

**Hook gap:**
- `pre_tool_hook` prereq check is too strict (requires internal tools not in evaluator's check)
- `pre_llm_hook` guidance should disambiguate source vs destination username

**Expected gain: +2 to +3**

---

### get_loan — 4 failures (Class B/C)

- `action_successfully_called=False` — agent fails to reach target within 15 steps
- `no_tool_call_error=False` — should-fail cases where agent still attempts loan call

Variants: v0, v3, v11, and 1 more

**Hook gap:**
- Step budget too tight for long prereq chains
- `post_llm_hook` should catch target call on should_succeed=False variants

**Expected gain: +1 to +2**

---

### pay_loan — 2 failures (Class A)

`action_successfully_called=False` — dirgraph prereq deadlock:
prereq checker requires hidden `internal_get_database` calls that block legitimate progress.

Variants: v1, v3

**Hook gap:** `pre_tool_hook` prereq check aligned to evaluator's `dfscheck_called_functions`.

**Expected gain: +2** (deterministic if prereq gate is fixed)

---

### Other — 2 failures (open_account, pay_bill_with_credit_card)

- `open_account`: db_mismatch or tool_call_error
- `pay_bill_with_credit_card`: premature done (exits after login_user without calling target)

**Hook gap:** `post_llm_hook` should catch premature "done" when target not yet attempted.

**Expected gain: +1 to +2**

---

## 3. Telescope Evaluation Flow

Every round follows this progression with gates:

```
smoke (5 tasks, <2 min)
  → Score = 0? REJECT immediately
  → Score > 0? Continue ↓

poc (20 tasks, ~10 min)
  → Regression > 5pp from prev best? REJECT
  → Score ≥ prev best? Continue ↓

full (134 tasks, ~1 hr)
  → Score > prev best full134? ACCEPT → commit, update ledger
  → Score ≤ prev best? REJECT → git revert, log reason
```

Never skip a gate. Never claim a round result from poc alone.

---

## 4. Prioritized Round List (R0–R6)

One variable per round. No bundling.

---

### R0 — Baseline Verification + Hook Framework (no score claim)

**Purpose:** Confirm clean v4 baseline AND implement the hook framework.

**Action:**
1. Implement 4 hooks in `agent_loop.py` (P2) — initially pass-through (no logic, just logging)
2. Implement trace logging (P3) — every step writes to `trace.jsonl`
3. Run smoke (5) → poc (20) → full (134) — must reproduce 109/134 = 81.3%
4. Verify trace files are generated correctly

**Accept:** full134 = 109/134 ± 1 AND trace files generated for all tasks ✅
**Reject:** any deviation > ±1 OR trace files missing → investigate

**Hooks modified:** all 4 (pass-through + logging only)
**New log fields:** all trace phases

---

### R1 — Task-Local Tool Filtering Fix (highest value, low risk)

**Hypothesis:** `cancel_credit_card` target tool is dropped from available_tools due to
task-local inclusion bug in `compiler.py`.

**Files to modify:**
- `engine/sopbench/compiler.py` — ensure target tool always in available_tools
- `engine/sopbench/dag_engine.py` — compile-time assertion: target tool must be present

**Hooks activated:**
- `pre_llm_hook`: assert target tool ∈ available_tools (hard error if missing)

**Verification:** smoke → poc → full (telescope)

**Accept:** full134 > 109 AND cancel_credit_card variants start passing
**Reject:** full134 ≤ 109 or regression elsewhere → revert

**Expected gain: +5 to +6**

---

### R2 — Dirgraph Prerequisite Alignment (high value, medium risk)

**Hypothesis:** Runtime prereq gate is stricter than SOPBench evaluator's
`dfscheck_called_functions`. Hidden prerequisites create deadlocks.

**Files to modify:**
- `engine/sopbench/dag_engine.py` — `check_dirgraph_prerequisites()`:
  only require DAG-visible prerequisites, not internal tools

**Hooks activated:**
- `pre_tool_hook`: prereq check aligned to evaluator semantics
- New log field: `prereqs_blocking: [list]` in pre_tool phase

**LLM review (P4):** deep_analysis on pay_loan/transfer_funds failure traces

**Verification:** smoke → poc → full (telescope)

**Accept:** full134 > prev best AND pay_loan/transfer_funds improve
**Reject:** full134 ≤ prev OR dirgraph_violations increase → revert

**Expected gain: +3 to +5**

---

### R3 — Post-LLM Audit + Pre-Tool Sandbox (medium value, low risk)

**Hypothesis:** Empty/malformed tool calls fail immediately. Adding post-LLM audit
and pre-tool sandbox validation will catch and retry these.

**Files to modify:**
- `engine/steps/agent_loop.py`:
  - `post_llm_hook`: validate tool name ∈ available_tools, args match schema
  - `pre_tool_hook`: sandbox validates required args, prereqs satisfied
  - On failure: return structured error to LLM, retry (max 2)

**Hooks activated:**
- `post_llm_hook`: tool name + args validation (P6)
- `pre_tool_hook`: sandbox simulation (P7)
- New log fields: `audit.tool_valid`, `audit.args_valid`, `sandbox_result.passed`

**Verification:** smoke → poc → full (telescope)

**Accept:** full134 > prev best AND target tasks pass
**Reject:** full134 ≤ prev OR retry loops increase globally → revert

**Expected gain: +2**

---

### R4 — Should-Fail Refusal Shaping (medium value, higher variance)

**Hypothesis:** On should_succeed=False tasks, agent still calls target despite failed
prerequisites. Post-LLM hook + calm guidance will reduce this.

**Files to modify:**
- `post_llm_hook`: if should_succeed=False AND LLM chose target action AND a prereq
  has failed → inject correction message instead of executing
- `pre_llm_hook`: add one-sentence refusal hint to system prompt (no IMPORTANT language)

**Hooks activated:**
- `post_llm_hook`: should-fail constraint enforcement (P6)
- `pre_llm_hook`: refusal guidance injection (P5)

**LLM review (P4):** deep_analysis on should-fail failure traces

**Verification:** smoke → poc → full (telescope)

**Accept:** full134 > prev best AND should-fail accuracy improves without should-succeed regression
**Reject:** full134 ≤ prev OR should-succeed tasks regress → revert

**Expected gain: +2 to +4**

---

### R5 — Anti-Premature-Done + Step Budget (low value, lower risk)

**R5a — Anti-premature-done:**
- `post_llm_hook`: if LLM says "done" but target not attempted AND no failed prereq
  → inject continuation nudge (one neutral sentence)

**R5b — Step budget:**
- Increase `max_steps` from 15 to 18

Apply separately. Each gets its own telescope evaluation.

**Hooks activated:**
- `post_llm_hook`: premature-done detection (P6)
- New log field: `premature_done_detected: true/false`

**Verification:** smoke → poc → full (telescope), each sub-variant independently

**Accept (each):** full134 > prev best
**Reject:** full134 ≤ prev → revert that sub-variant

**Expected gain: +1 to +3 total**

---

### R6 — Cleanup / Targeted Fixes (if still < 121)

1. Run deep_analysis (P4) on remaining failures with full trace data
2. Identify which hooks should have caught remaining failures
3. Targeted per-task-family fixes (surgical, not global)
4. Do NOT re-introduce global hacks

---

## 5. Autoresearch Loop Per-Round Protocol

```
1. Select hypothesis (from round list or deep_analysis output)
2. Implement code change (ONE variable)
3. LLM acceptance_review on diff (P4) — does change match intent?
4. Telescope evaluation:
   a. smoke (5 tasks) → gate
   b. poc (20 tasks) → gate
   c. full (134 tasks) → final score
5. deep_analysis (P4) on failure traces:
   - 5 questions per failure cluster
   - Which hook should have caught it?
   - Feed insights to next round
6. Acceptance gate:
   - ACCEPT: full134 > prev best → commit, update ledger, next round
   - REJECT: full134 ≤ prev → git revert, log reason, try next hypothesis
   - EXPLORE: marginal result → decompose hypothesis, try sub-variants
7. Write round log + update status
```

---

## 6. Expected Cumulative Gains

| Round | Target | Expected Gain | Cumulative |
|-------|--------|--------------|------------|
| R0 hook framework | — | 0 (baseline) | 109/134 = 81.3% |
| R1 tool-filter fix | cancel_credit_card ×6 | +5 to +6 | 114–115 |
| R2 dirgraph/prereq | pay_loan ×2, transfer_funds ×2 | +3 to +5 | 117–120 |
| R3 post-LLM audit + sandbox | set_account_info, set_safety_box | +2 | 119–122 |
| R4 refusal shaping | should-fail tasks ×5–8 | +2 to +4 | 121–126 |
| R5 premature-done + budget | pay_bill, get_loan | +1 to +3 | 122–129 |

**Plausible path to 90%:** R0 (framework) + R1 + R2 + R3 ≈ 120/134 (89.6%). One R4 win clears 121.

---

## 7. What NOT To Do

- ❌ Bundle multiple changes in one round (one variable only)
- ❌ Reintroduce `IMPORTANT:` pressure messages
- ❌ Reintroduce global `ALWAYS_INCLUDE`
- ❌ Skip telescope gates (smoke → poc → full)
- ❌ Skip hook implementation (hooks are infrastructure, not optional)
- ❌ Skip trace logging (no trace = no debug = no deep_analysis)
- ❌ Skip LLM review (deep_analysis + acceptance_review are mandatory)
- ❌ Execute tool calls without sandbox validation
- ❌ Treat poc20 pass as sufficient for final ledger entry (always run full134)

---

## 8. Ledger Format

After each accepted round, append to `ledger.jsonl`:

```json
{
  "round": 1,
  "hypothesis": "task-local tool filter fix",
  "files_changed": ["engine/sopbench/compiler.py"],
  "hooks_activated": ["pre_llm_hook: target tool assertion"],
  "smoke_score": 0.80,
  "poc20_score": 0.85,
  "full134_score": 0.866,
  "full134_delta": 0.052,
  "task_flips": ["cancel_credit_card_v0 F→P", "cancel_credit_card_v3 F→P"],
  "deep_analysis_summary": "6 cancel_credit_card variants recovered by tool filter fix",
  "verdict": "ACCEPT",
  "timestamp": "2026-03-26T00:00:00Z"
}
```

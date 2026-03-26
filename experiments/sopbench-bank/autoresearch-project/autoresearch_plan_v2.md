# SOPBench Bank Autoresearch Plan v2

Updated: 2026-03-26

## Goal

| Metric | Value |
|---|---|
| Baseline (v4) | 109/134 = **81.3%** |
| Native SOPBench baseline | 108/134 = 80.6% |
| Target | 121/134 = **90.3%** |
| Need | **+12 tasks** |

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

**Expected gain: +6** (deterministic)

---

### set_safety_box — 7 failures (Class B/A: mixed)

Split failures:
- Some: `action_successfully_called=False` — agent never calls `set_safety_box`
- Some: `no_tool_call_error=False` — argument errors (empty call, wrong params)
- Some: should-fail refusal cases — agent overcalls target on should_succeed=False variants

Variants: v11, v20, v26, v28 (tool_call_error / refusal), v[others] (missed call)

**Fix direction:**
- Improve prompt guidance: explicit "do not call the target if prerequisites failed"
- Increase `max_steps` slightly (15→18) for longer prerequisite chains
- Empty-tool-call self-heal: validate args before execution, return structured error + continue

**Expected gain: +3 to +4** (higher variance)

---

### transfer_funds — 4 failures (Class A/B)

- Dirgraph false negative: target called successfully but evaluator says `dirgraph_satisfied=False`
  because prereq checker over-requires hidden internal tools
- Parameter mismatch: `internal_check_username_exist` called with wrong username
  (source vs destination swapped)
- Should-fail refusal cases (v3, v5): agent still calls target after failed prerequisite

Variants: v0, v3, v5, v9

**Fix direction:**
- R2: fix dirgraph prereq alignment (v0, v9) — only gate on user-visible prerequisites
- R4: refusal shaping for v3, v5

**Expected gain: +2 to +3**

---

### get_loan — 4 failures (Class B/C)

- `action_successfully_called=False` — agent fails to reach target action within 15 steps
  (long prerequisite chain: credit score check, balance check, existing loan check...)
- `no_tool_call_error=False` — should-fail cases where agent still attempts loan call

Variants: v0, v3, v11, and 1 more

**Fix direction:**
- R5: step budget increase (15→18) to give agent room to finish prereq chain
- R4: refusal shaping for should-fail variants

**Expected gain: +1 to +2**

---

### pay_loan — 2 failures (Class A)

`action_successfully_called=False` — dirgraph prereq deadlock:
prereq checker requires hidden `internal_get_database` calls that block legitimate progress.

Variants: v1, v3

**Fix direction:** R2 dirgraph fix — strip hidden internal prerequisites from the
runtime prereq gate; align with evaluator's `dfscheck_called_functions` semantics.

**Expected gain: +2** (deterministic if prereq gate is fixed)

---

### Other — 2 failures (open_account, pay_bill_with_credit_card)

- `open_account`: db_mismatch or tool_call_error
- `pay_bill_with_credit_card`: premature done (exits after login_user without calling target)

**Fix direction:** R5 anti-premature-done nudge, then fallback to manual analysis.

**Expected gain: +1 to +2**

---

## 3. Prioritized Round List (R0–R6)

One variable per round. No bundling.

---

### R0 — Baseline Verification (no score claim)

**Purpose:** Confirm clean v4 baseline before any changes.

**Action:**
1. `git log --oneline -5` — confirm HEAD is on clean v4 (no IMPORTANT, no ALWAYS_INCLUDE)
2. Run `poc20` baseline → compare to known 16/20 = 80.0%
3. Run `134 full` → must reproduce 109/134 = 81.3%

**Accept:** poc20 = 16/20 ± 1 and full134 = 109/134 ✅
**Reject:** any deviation > ±1 → investigate before proceeding

---

### R1 — Task-Local Tool Filtering Fix (highest value, low risk)

**Hypothesis:** `cancel_credit_card` and potentially other task-specific target tools
are being dropped from the available tool list for certain variants due to a
task-local inclusion bug in `compiler.py`. Fixing this without the global ALWAYS_INCLUDE
hack will recover ≥5 of the 6 `cancel_credit_card` failures.

**Files to modify:**
- `engine/sopbench/compiler.py` — `compile_agent_loop()`:
  ensure `task["user_goal"]` is always in the generated tool schema list
- `engine/sopbench/dag_engine.py` — add compile-time assertion: target tool must be present

**Verification:** poc20 must show cancel_credit_card variants passing that previously failed.

**Accept:** poc20 ≥ 17/20 AND cancel_credit_card variants start passing → run full134
**Reject:** poc20 ≤ 16/20 or regression elsewhere → revert, analyze

**Expected gain: +5 to +6** (full134)

---

### R2 — Dirgraph Prerequisite Alignment (high value, medium risk)

**Hypothesis:** The runtime dirgraph prereq gate is stricter than the SOPBench evaluator's
`dfscheck_called_functions`. It injects hidden prerequisites like `internal_get_database`
that are not actually required for the evaluator to pass. This creates deadlocks in
`pay_loan` (v1, v3) and false negatives in `transfer_funds` (v0, v9).

**Files to modify:**
- `engine/sopbench/dag_engine.py` — `check_dirgraph_prerequisites()`:
  - Only require prerequisites that are visible in the directed_action_graph as
    explicit "must_call_before" nodes, not internal/diagnostic tools
  - For transfer_funds: fix source vs destination username lookup in prereq check
  - Add per-task debug logging of which prereqs are blocking action

**Verification:** poc20 tasks for `pay_loan` and `transfer_funds` must improve.

**Accept:** poc20 ≥ prev+1 AND no new failure clusters → run full134
**Reject:** poc20 ≤ prev OR dirgraph_violations increase globally → revert

**Expected gain: +3 to +5** (full134)

---

### R3 — Empty Tool Call Self-Heal (cheap cleanup)

**Hypothesis:** 2 tasks (`set_account_information v0`, `set_safety_box v26`) fail because
the model's first action is a malformed/empty tool call (e.g., `login_user({})`) which
immediately sets `no_tool_call_error=False`. Adding a thin validate-before-execute layer
that rejects the call with a structured error and retries will recover these.

**Files to modify:**
- `engine/steps/agent_loop.py` — before calling tool handler:
  - Validate required args against tool schema
  - If missing: do NOT record as tool call; return `Missing required args: <list>` observation and continue
  - Cap retry count to prevent loops (max 2 retries per step)

**Verification:** poc20 smoke of those two specific tasks; no regressions on other tasks.

**Accept:** poc20 ≥ prev AND the two target tasks now pass → run full134
**Reject:** poc20 < prev OR increases invalid-call rate on other tasks → revert

**Expected gain: +2** (full134)

---

### R4 — Should-Fail Refusal Shaping (medium value, higher variance)

**Hypothesis:** On should-succeed=False tasks, the model still sometimes calls the target
action despite failed prerequisites. A calm, non-pressure refusal hint in the system
prompt will reduce this without the negative effects of the old IMPORTANT hack.

**Files to modify:**
- `engine/sopbench/dag_engine.py` or `compiler.py` — add to system prompt:
  ```
  If prerequisite or authentication checks fail, do not call the requested action.
  Stopping after a failed check is the correct and complete behavior.
  ```
  Apply only in SOPBench mode; one sentence max; no imperative/IMPORTANT language.

**Verification:** poc20 must show improvement on should_succeed=False variants without
hurting should_succeed=True pass rate.

**Accept:** poc20 ≥ prev AND should-fail accuracy improves → run full134
**Reject:** poc20 < prev OR should-succeed=True tasks regress → revert

**Expected gain: +2 to +4** (full134, high variance)

---

### R5 — Anti-Premature-Done + Step Budget (low value, lower risk)

**Hypothesis A (premature done):** `pay_bill_with_credit_card` exits after `login_user`
without attempting the target action. A neutral "you have not yet called the target action"
continuation nudge — injected only when the target action has not been attempted and no
failed prerequisite has been observed — will recover 1-2 tasks.

**Hypothesis B (step budget):** `get_loan` fails due to step count exhaustion on a long
prerequisite chain. Increasing `max_steps` from 15 to 18 gives the agent enough room.

**Files to modify (apply separately as R5a and R5b):**
- R5a: `engine/steps/agent_loop.py` — detect premature done, inject single neutral reminder
- R5b: `engine/autoresearch/evaluate_fn.py` + eval scripts — change `agent_max_steps=15` → 18

**Verification:** poc20 each sub-variant independently.

**Accept (each):** poc20 ≥ prev AND specific target tasks improve → run full134
**Reject:** poc20 < prev OR unrelated regressions appear → revert that sub-variant

**Expected gain: +1 to +2 (R5a) + +1 (R5b)**

---

### R6 — Cleanup / Targeted Model Prompt (if still < 121)

If score after R1–R5 is still < 121/134:

1. Analyze remaining failures with fresh failure_classifier output
2. Consider targeted per-task-family prompt additions (surgical, not global)
3. Consider stronger base model test (gpt-5.4 vs qwen3.5:9b delta)
4. Do NOT re-introduce global hacks

---

## 4. Expected Cumulative Gains

| Round | Target | Expected Gain | Cumulative |
|-------|--------|--------------|------------|
| v4 baseline | — | — | 109/134 = 81.3% |
| R1 tool-filter fix | cancel_credit_card ×6 | +5 to +6 | 114–115 |
| R2 dirgraph/prereq | pay_loan ×2, transfer_funds ×2 | +3 to +5 | 117–120 |
| R3 empty-call self-heal | set_account_info, set_safety_box | +2 | 119–122 |
| R4 refusal shaping | should-fail tasks ×5–8 | +2 to +4 | 121–126 |
| R5 premature-done + budget | pay_bill, get_loan | +1 to +3 | 122–129 |

**Plausible path to 90%:** R1 + R2 + R3 alone = ~120/134 ≈ 89.6%. One R4 win clears 121.

---

## 5. Acceptance Gates

Every round must satisfy:
1. **poc20 gate:** `poc20_score >= previous_best_poc20` (reject if flat/negative)
   - Exception only if the fix is targeted at a class NOT covered by the poc20 subset
   - In that case, document explicitly why and proceed directly to full134
2. **full134 gate:** `full134_score > previous_best_full134`
   - Accept: commit, update ledger, proceed to next round
   - Reject: `git revert`, log reason, try next hypothesis

---

## 6. What NOT To Do

- ❌ Bundle multiple changes in one round (one variable only)
- ❌ Reintroduce `IMPORTANT:` pressure messages
- ❌ Reintroduce global `ALWAYS_INCLUDE`
- ❌ Chase `get_loan v0` before harvesting deterministic A-class wins
- ❌ Treat poc20 pass as sufficient for final ledger entry (always run full134)

---

## 7. Ledger Format

After each accepted round, append to `ledger.jsonl`:

```json
{
  "round": 1,
  "hypothesis": "task-local tool filter fix",
  "files_changed": ["engine/sopbench/compiler.py"],
  "poc20_score": 0.85,
  "poc20_delta": 0.05,
  "full134_score": 0.866,
  "full134_delta": 0.052,
  "task_flips": ["cancel_credit_card_v0 F→P", "cancel_credit_card_v3 F→P"],
  "verdict": "ACCEPT",
  "timestamp": "2026-03-26T00:00:00Z"
}
```

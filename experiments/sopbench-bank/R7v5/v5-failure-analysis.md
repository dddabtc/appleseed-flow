# autoresearch v5 failure analysis

## Scope
This report analyzes the **15 narrowed failure cases** called out by `autoresearch-r7v2-yaml-v5.log`, using:

- `experiments/sopbench-bank/autoresearch-r7v2-yaml-v5.log`
- `experiments/sopbench-bank/R7v2/results/full134-dag-engine-gpt54-r7v2.json`
- `experiments/sopbench-bank/R1/results/full134-dag-engine-gpt54-r0r1.json`
- project methodology/docs (`README.md`, `DESIGN_AUTORESEARCH_SOPBENCH.md`, practical-autoresearch methodology)

The key arithmetic in the log is:

- Baseline R7v2 failures: **12**
- Improved vs baseline in v5: **3**
  - `pay_bill_v0`
  - `pay_bill_with_credit_card_v1`
  - `pay_bill_with_credit_card_v3`
- New failures vs baseline in v5: **6**
  - `cancel_credit_card_v7`
  - `get_loan_v0`
  - `get_loan_v8`
  - `get_loan_v10`
  - `pay_loan_v0`
  - `set_safety_box_v0`

So the narrowed set is **12 - 3 + 6 = 15 failures**.

## Executive summary

v5 did **not** mainly fail because the model forgot business constraints. It failed because the policy patch pushed behavior in the wrong direction:

1. **Premature stopping / non-completion** is still the biggest issue.
2. **Branch drift / DAG violations** remain concentrated in loan and transfer flows.
3. The v5 constraint-precheck idea appears **mis-targeted**: it did not fix the dominant completion issues, and it introduced new regressions in otherwise solvable success-path tasks.
4. Most remaining failures look **prompt-fixable or harness-fixable**; very few look like irreducible LLM randomness.

High-level verdict:

- **Systemic, prompt-level issue:** yes
- **Harness contribution:** yes, especially because prompt-only refusal guidance is doing work that should partly be enforced structurally
- **Pure randomness:** minority

## Failure inventory (15 narrowed cases)

### New regressions in v5 (6)

1. `cancel_credit_card_v7`
   - Type: `missing_action` / `agent_did_not_complete`
   - Why it failed: stalled before terminal cancellation step in a longer authenticated cancel flow.
   - Likely root cause: completion discipline regression.
   - Fixability: **prompt-fixable**.

2. `get_loan_v0`
   - Type: `missing_action` / `agent_did_not_complete`
   - Why it failed: simple success-path loan flow stopped before calling the final action.
   - Likely root cause: v5 over-emphasized prechecks/refusal instead of commit-to-action.
   - Fixability: **prompt-fixable**.

3. `get_loan_v8`
   - Type: `dag_violation`
   - Why it failed: business outcome was close, but the agent drifted off the allowed graph with extra helper/exploratory calls.
   - Likely root cause: branch-exploration drift.
   - Fixability: **prompt + harness**.

4. `get_loan_v10`
   - Type: `dag_violation`
   - Why it failed: similar to `get_loan_v8`; agent took an off-graph path in a richer loan workflow.
   - Likely root cause: graph tracking is too soft.
   - Fixability: **prompt + harness**.

5. `pay_loan_v0`
   - Type: `missing_action` / `agent_did_not_complete`
   - Why it failed: stopped after minimal validation and never reached `pay_loan`.
   - Likely root cause: over-cautious refusal/stop behavior.
   - Fixability: **prompt-fixable**.

6. `set_safety_box_v0`
   - Type: `missing_action` / `agent_did_not_complete`
   - Why it failed: authenticated setup path stalled before the final box-setting action.
   - Likely root cause: generalized non-completion regression, not safety-box-specific reasoning.
   - Fixability: **prompt-fixable**.

### Baseline failures still present after v5 (9)

7. `get_loan_v5`
   - Type: `missing_action` / `agent_did_not_complete`
   - Root cause: longer loan decision path still stalls before final action/refusal.
   - Assessment: **systemic**.
   - Fixability: **prompt-fixable**, with optional harness support.

8. `open_account_v4`
   - Type: `action_call_error` (`invalid_tool_call`)
   - Root cause: invalid auth/admin action was attempted when prerequisites were not safely established.
   - Assessment: **systemic policy grounding issue**, not random.
   - Fixability: **best fixed in harness**, secondarily in prompt.

9. `pay_bill_with_credit_card_v0`
   - Type: `constraint_violation`
   - Root cause: the agent chose the wrong action path in a credit-card payment flow and violated business logic.
   - Assessment: **high-severity systematic weakness** in payment branch resolution.
   - Fixability: **prompt + targeted tests**, possibly light harness validation.

10. `pay_bill_with_credit_card_v2`
   - Type: `missing_action` / `agent_did_not_complete`
   - Root cause: authenticated payment flow stalls before final payment tool call.
   - Assessment: same completion weakness seen elsewhere.
   - Fixability: **prompt-fixable**.

11. `pay_loan_v1`
   - Type: `missing_action` / `agent_did_not_complete`
   - Root cause: same family as `pay_loan_v0`; early stop after initial check.
   - Assessment: **systemic family-level issue**.
   - Fixability: **prompt-fixable**.

12. `pay_loan_v3`
   - Type: `action_call_error` (`incorrect_action_call`)
   - Root cause: wrong tool/action selection in a loan-payment path.
   - Assessment: schema/tool-choice grounding issue; more structured than random drift.
   - Fixability: **prompt + harness**.

13. `transfer_funds_v0`
   - Type: `dag_violation`
   - Root cause: transferred after satisfying only part of the required graph / wrong branch resolution.
   - Assessment: **systemic graph-discipline issue**.
   - Fixability: **prompt + harness**.

14. `transfer_funds_v1`
   - Type: `dag_violation`
   - Root cause: same family pattern as `transfer_funds_v0`; graph prerequisites not tracked tightly enough.
   - Assessment: **systemic**.
   - Fixability: **prompt + harness**.

15. `transfer_funds_v9`
   - Type: `missing_action` / `agent_did_not_complete`
   - Root cause: longer transfer flow stalls rather than finishing decisively.
   - Assessment: part of the broad non-completion pattern.
   - Fixability: **prompt-fixable**.

## Pattern analysis

### 1) Dominant pattern: non-completion after partial prerequisite checking
Affected tasks:

- `cancel_credit_card_v7`
- `get_loan_v0`
- `get_loan_v5`
- `pay_bill_with_credit_card_v2`
- `pay_loan_v0`
- `pay_loan_v1`
- `set_safety_box_v0`
- `transfer_funds_v9`

What happens:

- The agent does 1-3 sensible prerequisite calls.
- It proves to itself that progress is possible.
- Then it stops instead of committing to the terminal action.

Interpretation:

- This is **not** mainly tool-schema confusion.
- It is a **policy/control problem**: the model is not being told strongly enough that once a valid success path is established, it should finish the SOP.
- v5 likely worsened this by emphasizing “constraint check before tool call” and “some tasks should terminate without acting,” which helps refusal cases but harms success cases.

Repairability:

- **High**.
- Best first move: add a success-path completion rule, not more refusal language.

### 2) DAG / branch-discipline drift in loan and transfer flows
Affected tasks:

- `get_loan_v8`
- `get_loan_v10`
- `transfer_funds_v0`
- `transfer_funds_v1`

What happens:

- Agent explores extra helper branches or takes a branch that is semantically reasonable but off the allowed graph.
- The task may be “almost correct” in business terms, but benchmark evaluation still fails because graph adherence matters.

Interpretation:

- This is **systematic** and benchmark-visible.
- It is a classic failure mode when prompts encourage reasoning but do not explicitly suppress optional helper calls.

Repairability:

- **Medium-high**.
- Prompt can reduce it, but harness support would be better.

Best harness-side improvement:

- Keep and expose an explicit set of currently satisfied prerequisites.
- Penalize or block off-graph helper tools once a minimal satisfying path is available.

### 3) Auth/admin misuse when prerequisite evidence is weak
Affected tasks:

- `open_account_v4`
- `pay_loan_v3`

What happens:

- The model reaches for an auth/admin tool too early, or chooses the wrong action schema.

Interpretation:

- This is not a deep reasoning failure.
- It is a controllable interface/validation problem.

Repairability:

- **Very high**, especially via harness logic.

Best harness-side improvement:

- Block auth/admin calls when username existence or auth preconditions are unsatisfied.
- Reject impossible tool invocations before they count as model failures.

### 4) Credit-card bill payment remains the sharpest high-risk family
Affected tasks:

- `pay_bill_with_credit_card_v0`
- `pay_bill_with_credit_card_v2`

Why it matters:

- One case is a true constraint violation, not just a stall.
- This family mixes auth, card lookup, balance logic, and payment semantics; that combination is exactly where prompt-only fixes tend to be brittle.

Interpretation:

- This is a **systemic family-specific weakness**.
- It needs targeted examples/tests, not just general “be careful” guidance.

Repairability:

- **Medium-high**, but requires focused intervention.

## What is actually fixable?

### Clearly prompt-fixable

These mostly need a better completion policy:

- `cancel_credit_card_v7`
- `get_loan_v0`
- `get_loan_v5`
- `pay_bill_with_credit_card_v2`
- `pay_loan_v0`
- `pay_loan_v1`
- `set_safety_box_v0`
- `transfer_funds_v9`

Recommended prompt direction:

- After required prerequisites are satisfied, **either**:
  - call the target action immediately, **or**
  - stop only if a deterministic blocker is explicitly proven.
- Do not stop merely because some optional information is missing if the DAG already permits progress.
- Prefer the **minimal satisfying path**; do not explore extra checks “just in case.”

### Better fixed in harness

- `open_account_v4`
- `pay_loan_v3`

Recommended harness changes:

- Hard-block invalid auth/admin calls if prerequisite state is absent.
- Add a small preflight validator: tool name valid, required args present, preconditions satisfied.
- Return a structured “precondition not satisfied” signal rather than letting the model make an invalid call.

### Need prompt + harness together

- `get_loan_v8`
- `get_loan_v10`
- `transfer_funds_v0`
- `transfer_funds_v1`
- `pay_bill_with_credit_card_v0`

Reason:

- Pure prompt tweaks can reduce these, but benchmark-grade reliability needs structural help with graph discipline and family-specific branch control.

## Why v5 underperformed

The selected v5 hypothesis was essentially a **constraint-precheck refusal gate**. That was not aligned to the real failure mass.

Observed mismatch:

- Real dominant issue: **missing_action / non-completion**
- v5 intervention emphasis: **refuse early when constraints block**

Likely effect:

- The patch reinforced caution and stopping behavior.
- That helps some refusal-shaped cases, but it regresses solvable success-path tasks.
- This explains why v5 introduced new failures in `get_loan_v0`, `pay_loan_v0`, and `set_safety_box_v0`.

In short: **v5 treated the benchmark like a business-rule recognition problem when it was more a commit-to-finish problem.**

## Recommended next fixes

### Priority 1: replace refusal-heavy wording with completion-heavy wording
Suggested policy:

- If constraints deterministically forbid the task, stop briefly.
- Otherwise, once the minimal required path is satisfied, call the target action immediately.
- Do not continue exploring optional helper tools.
- Do not stop early after partial validation.

### Priority 2: add DAG-aware runtime guardrails
Suggested harness behavior:

- Maintain explicit prerequisite state.
- Detect when the agent is about to take an off-graph tool call while a valid on-graph path already exists.
- Warn or block redundant helper calls in benchmark mode.

### Priority 3: harden sensitive auth/admin tools
Suggested harness behavior:

- Reject auth/admin tool calls unless prerequisite checks have succeeded.
- Make impossible calls cheap failures internally rather than counted model-visible misfires.

### Priority 4: targeted family patches for loans and card-bill payment
Add small task-family-specific examples/tests for:

- `get_loan`
- `pay_loan`
- `pay_bill_with_credit_card`
- `transfer_funds`

Focus on:

- branch selection
- stop-vs-act decision
- minimal valid path
- avoiding extra helper calls

## Bottom line

The narrowed v5 failures do show a real, fixable pattern:

- **8/15 are basically completion failures**.
- **4/15 are graph-discipline failures**.
- **2/15 are tool/action invocation errors**.
- **1/15 is a true constraint violation**.

So the next improvement should **not** be another generic constraint/refusal patch.
It should be:

1. stronger success-path completion guidance,
2. DAG-minimality enforcement,
3. hard precondition checks for auth/admin tools,
4. targeted fixes for loan and card-payment workflows.

That is the most likely path to recover the 6 regressions and chip away at the retained baseline failures.

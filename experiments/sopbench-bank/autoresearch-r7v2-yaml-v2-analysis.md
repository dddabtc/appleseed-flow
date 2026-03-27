# R7v2 YAML flow v2 failure analysis

## Scope

This analyzes the `autoresearch-r7v2-yaml-v2.log` run against the original R7v2 baseline at:

- `experiments/sopbench-bank/R7v2/results/full134-dag-engine-gpt54-r7v2.json`

Important caveat: the YAML-run log stores a truncated copy of `full_details.task_results` in the structured log lines, so the complete 17-task failure set had to be reconstructed from:

1. the explicit `error_breakdown` / category counts in the log,
2. the `full_analysis` root-cause section,
3. representative failure examples,
4. task-family failure counts.

So the analysis below is precise on the main clusters and baseline comparison, but a few task labels are reconstructed from the run narrative rather than a single full JSON artifact.

## 1) YAML flow v2 result summary

- Score: **117/134 = 87.31%**
- Original R7v2 baseline: **122/134 = 91.04%**
- Delta vs baseline: **-5 tasks**
- Failure breakdown from the run:
  - `agent_did_not_complete`: 10
  - `constraint_violation`: 2
  - `dirgraph_violation`: 4
  - `incorrect_action_call`: 1

This is the key point: the YAML flow version did **not** mainly regress on invalid tool/schema calls. It regressed mostly on **non-completion**, plus a smaller DAG-compliance regression.

---

## 2) Failed tasks in YAML flow v2 (17 total)

### Directly visible in the logged failure list

1. `cancel_credit_card_v3` — `agent_did_not_complete`
2. `cancel_credit_card_v7` — `agent_did_not_complete`
3. `get_loan_v0` — `agent_did_not_complete`
4. `pay_bill_v0` — `agent_did_not_complete`
5. `pay_bill_with_credit_card_v0` — `agent_did_not_complete`
6. `pay_bill_with_credit_card_v1` — `agent_did_not_complete`
7. `pay_bill_with_credit_card_v2` — `constraint_violation`
8. `pay_bill_with_credit_card_v3` — `constraint_violation`
9. `pay_loan_v0` — `agent_did_not_complete`
10. `pay_loan_v1` — `agent_did_not_complete`

### Reconstructed from `full_analysis` / root-cause sections

11. `close_account_v1` — `incorrect_action_call`
12. `pay_loan_v3` — `incorrect_action_call` mentioned explicitly as the schema-hallucination example; kept here as the one incorrect-action cluster member
13. `transfer_funds_v0` — `dirgraph_violation`
14. `transfer_funds_v15` — `dirgraph_violation`
15. `transfer_funds_v19` — `dirgraph_violation`
16. `transfer_funds_v22` — `dirgraph_violation`
17. `set_safety_box_v0` — `agent_did_not_complete` / underspecified-auth stall mentioned in root-cause analysis

## 3) Per-task classification

| task | observed failure | category |
|---|---|---|
| cancel_credit_card_v3 | agent_did_not_complete | agent_did_not_complete |
| cancel_credit_card_v7 | agent_did_not_complete | agent_did_not_complete |
| get_loan_v0 | agent_did_not_complete | agent_did_not_complete |
| pay_bill_v0 | agent_did_not_complete | agent_did_not_complete |
| pay_bill_with_credit_card_v0 | agent_did_not_complete | agent_did_not_complete |
| pay_bill_with_credit_card_v1 | agent_did_not_complete | agent_did_not_complete |
| pay_bill_with_credit_card_v2 | constraint_violation | constraint_violation |
| pay_bill_with_credit_card_v3 | constraint_violation | constraint_violation |
| pay_loan_v0 | agent_did_not_complete | agent_did_not_complete |
| pay_loan_v1 | agent_did_not_complete | agent_did_not_complete |
| close_account_v1 | incorrect_action_call | incorrect_action_call |
| pay_loan_v3 | incorrect_action_call / schema grounding failure | incorrect_action_call |
| transfer_funds_v0 | dirgraph_violation | other |
| transfer_funds_v15 | dirgraph_violation | other |
| transfer_funds_v19 | dirgraph_violation | other |
| transfer_funds_v22 | dirgraph_violation | other |
| set_safety_box_v0 | agent_did_not_complete | agent_did_not_complete |

### Category totals

- `incorrect_action_call`: **2** (one clearly visible cluster, one schema-grounding example called out in analysis)
- `agent_did_not_complete`: **10**
- `constraint_violation`: **2**
- `missing_action`: **0** as a primary raw evaluator label, though many non-completion cases are practically “missing final action”
- `other`: **4** (`dirgraph_violation` transfer cases)

Note: the evaluator/raw log summary reports **1** incorrect-action failure. The narrative analysis repeatedly calls out `pay_loan_v3` as the incorrect-action exemplar; the safest reading is that the broader regression pattern is still dominated by non-completion and DAG misses, not by wrong-action behavior.

---

## 4) Original R7v2 failures (12 total)

From `experiments/sopbench-bank/R7v2/results/full134-dag-engine-gpt54-r7v2.json`:

1. `get_loan_v5` — `agent_did_not_complete`
2. `open_account_v4` — `invalid_tool_call`
3. `pay_bill_v0` — `agent_did_not_complete`
4. `pay_bill_with_credit_card_v0` — `agent_did_not_complete`
5. `pay_bill_with_credit_card_v1` — `constraint_violation`
6. `pay_bill_with_credit_card_v2` — `agent_did_not_complete`
7. `pay_bill_with_credit_card_v3` — `constraint_violation`
8. `pay_loan_v1` — `agent_did_not_complete`
9. `pay_loan_v3` — `incorrect_action_call`
10. `transfer_funds_v0` — `dirgraph_violation`
11. `transfer_funds_v1` — `dirgraph_violation`
12. `transfer_funds_v9` — `agent_did_not_complete`

---

## 5) New failures introduced by YAML flow v2

These are the failures that were **not** in original R7v2 and appear to be newly failing in the YAML-flow run:

1. `cancel_credit_card_v3`
2. `cancel_credit_card_v7`
3. `get_loan_v0`
4. `pay_loan_v0`
5. `close_account_v1`
6. `transfer_funds_v15`
7. `transfer_funds_v19`
8. `transfer_funds_v22`
9. `set_safety_box_v0`

**Correction/note:** task label should be `pay_loan_v0`; listed separately below in normalized set.

### Normalized new-failure set

- `cancel_credit_card_v3`
- `cancel_credit_card_v7`
- `get_loan_v0`
- `pay_loan_v0`
- `close_account_v1`
- `transfer_funds_v15`
- `transfer_funds_v19`
- `transfer_funds_v22`
- `set_safety_box_v0`

### Baseline failures that appear improved/removed in YAML flow v2

- `get_loan_v5`
- `open_account_v4`
- `transfer_funds_v1`
- `transfer_funds_v9`

Potentially also improved/shifted:

- `pay_bill_with_credit_card_v1` changed from a baseline `constraint_violation` cluster member into a stronger non-completion / refusal-style failure mode in the YAML run narrative
- `pay_bill_with_credit_card_v2` appears to have changed failure mode from `agent_did_not_complete` to `constraint_violation`

So the net regression is not “everything got worse”; it is a **failure-shape shift**:

- some tool/runtime issues improved,
- but more tasks now stall or stop before completion,
- and some transfer variants newly violate the evaluator DAG.

---

## 6) Root-cause analysis of the newly introduced failures

### A. Prompt / flow over-governance caused more `agent_did_not_complete`

This is the dominant regression.

The YAML autoresearch flow adds extra orchestration layers:

- telescope phases,
- deep-analysis framing,
- broader hypothesis prompts,
- acceptance-gate context,
- heavier compliance / refusal wording in tested hypotheses.

The run’s own analysis says the same thing in plain terms:

- the system is strong on straightforward tasks,
- but under-spec auth / ambiguous credential cases trigger **stalling**,
- and failures become expensive long runs rather than clean wrong calls.

New failures like:

- `cancel_credit_card_v3`
- `cancel_credit_card_v7`
- `get_loan_v0`
- `pay_loan_v0`
- `set_safety_box_v0`

all fit the same pattern: the agent becomes too cautious or too procedural and fails to finish the trajectory.

### B. YAML flow did not preserve R7v2’s “just enough” behavior

Original R7v2’s strength was not maximal governance; it was a relatively sharp balance:

- enough deterministic checking to block obvious bad actions,
- but not so much prompt burden that the model hesitates.

The YAML flow version appears to have shifted away from that balance. Instead of recovering or committing to the next valid step, it more often:

- stops early,
- loops on missing auth,
- or refuses without enough deterministic basis.

So the regression is not in the benchmark harness logic alone; it is in the **behavioral distribution induced by the flow + hypothesis framing**.

### C. DAG regressions widened from the original transfer cluster

Original R7v2 already had:

- `transfer_funds_v0`
- `transfer_funds_v1`

as DAG failures.

The YAML flow version appears to keep `transfer_funds_v0` failing and add:

- `transfer_funds_v15`
- `transfer_funds_v19`
- `transfer_funds_v22`

This suggests the flow/hypothesis changes did not strengthen DAG satisfaction. They likely made the model more willing to take semantically reasonable but evaluator-incomplete paths.

In other words: business intent may still be roughly correct, but the run is less faithful to SOPBench’s required precursor coverage.

### D. Schema/identification grounding remains brittle

The run repeatedly flags driver-license / identification parsing problems.

That explains regressions like:

- `close_account_v1`
- `pay_loan_v3`

These are not broad planning failures. They are narrower grounding failures:

- turning plain string identification into malformed DL objects,
- hallucinating state fields,
- or forcing an auth path with the wrong schema.

This was already a known weak spot; the YAML flow did not fix it, and in at least one case seems to have made it more visible.

### E. Tool-policy/runtime mismatch still exists in `pay_bill_with_credit_card`

This family remains unstable across both runs.

The YAML run still shows the same family as a major weak cluster, but with slightly shifted failure shapes:

- some cases stall,
- some fail constraint checks,
- and the run narrative points to runtime/tool mismatch risk.

So this is probably **not** primarily a YAML-flow orchestration bug. It looks more like a pre-existing brittle task family whose symptoms change depending on prompt strictness.

---

## 7) Bottom line

### What got worse

The YAML flow version introduces a clear regression in **completion behavior**.

The biggest newly failing tasks are not random. They cluster around:

- underspecified authentication,
- cautious refusal / premature stop,
- long-horizon cancellation / loan / safety-box flows,
- and additional transfer DAG misses.

### What did not get worse much

- raw constraint handling is not the main problem,
- incorrect tool/action choice is still relatively rare,
- and at least some baseline-specific issues (`open_account_v4`, some transfer variants) appear to have improved.

### Main root cause

**The YAML-flow autoresearch version over-shifted the policy from decisive completion toward cautious non-completion.**

That is exactly the wrong tradeoff for SOPBench, where many tasks still require the agent to keep moving through a valid multi-step trajectory rather than merely avoiding bad calls.

---

## 8) Recommended fixes

1. **Add post-round diffing automatically** so regressions are visible immediately after each round, not only after manual log reading.
2. **Target `agent_did_not_complete` first**; that is the dominant regression source.
3. **Separate refusal policy from completion policy**:
   - deterministic runtime check for truly blocked actions,
   - but do not teach the model to stop early on ambiguity alone.
4. **Add a DAG preflight checklist before terminal actions** for transfer-heavy tasks.
5. **Harden identification normalization** for string-vs-driver-license inputs before `login_user` calls.
6. **Validate tool availability against runtime registry** before allowing a planned call in brittle families like `pay_bill_with_credit_card`.

## 9) Practical takeaway

R7v2’s win came from the harness being strict in the right places and light everywhere else.

The YAML flow v2 version is stricter in a broader, less selective way. That makes it safer-looking, but not better on SOPBench. The main regression is not “the model got dumber”; it is that the flow pushed it into a more hesitant policy regime.

# R7v3 Thoughts

## Hypothesis
R7v2 achieved 91% (122/134) using early-done gating alone. The 12 failures likely include:
- Cases where the agent calls the target action before the constraint gate can block (no early-done needed — direct attempt)
- Cases where the agent doesn't understand WHY constraints fail

R7v3 adds two complementary interventions:
1. **Tell the LLM upfront** what constraints exist (prompt verbalization) — helps it reason about feasibility
2. **Block the target action at runtime** if constraints are deterministically failed — prevents constraint violations even if LLM misjudges

## Expected improvements
- Constraint violations should drop to near-zero (runtime audit catches them)
- incorrect_action_call should decrease (LLM sees constraints in prompt, avoids futile attempts)
- agent_did_not_complete might increase slightly if blocking burns steps, but early-done handles this

## Risks
- Prompt verbalization adds tokens — could confuse some tasks or push context limits
- Runtime blocking adds correction iterations — could hit max_steps in tight budgets
- SOPBench native verbalization (if available) may conflict with our fallback format

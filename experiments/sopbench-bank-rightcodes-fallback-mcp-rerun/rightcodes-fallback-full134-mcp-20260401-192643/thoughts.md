### Post-experiment reflections

**1. Initial expectation**  
The expectation was that this would be a mostly neutral recheck of the full-134 setup, with `right.codes` as the primary OpenAI-compatible endpoint and `apiport` as fallback, run in clean inner/outer directories to reduce contamination from prior state. I did not expect a major gain, but I did expect the score to stay near baseline if endpoint routing was functionally equivalent.

**2. What actually happened**  
The run regressed meaningfully: **0.91 → 0.8358** (**-0.0742**, or **10 fewer passes out of 134**). The failures were not scattered randomly. The sampled failures clustered in **generation_error** modes:
- repeated **`get_loan` → `agent_did_not_complete`** around **51–56s**
- repeated **`apply_credit_card` → `dirgraph_violation`**
- several **constraint_violation** failures across **`close_account`**, **`pay_loan`**, and **`transfer_funds`**

So this was not just noise; the pattern points to systematic generation instability.

**3. What was surprising or unexpected?**  
The biggest surprise was the size of the drop. A fresh directory layout was meant to make the run cleaner, not worse, and endpoint substitution alone should not have produced this much damage if behavior were truly equivalent. It was also notable that the sampled failures showed **no retrieval-related evidence** at all; everything pointed back to generation, completion, or structure/constraint handling. The repeated non-completions near the same elapsed time are especially suspicious and suggest timeout or termination behavior rather than task-specific misunderstanding.

**4. What would I do differently?**  
I changed too many variables at once. Next time I would run a strict A/B:
- same benchmark
- same directories/layout
- same credentials/model settings
- only change **endpoint routing**
Then I would do a second run changing only the directory isolation. I would also collect the **full failure inventory and traces**, not just sampled failures, so I can separate broad drift from a few concentrated failure clusters.

**5. What insight carries forward to the next experiment?**  
The main carry-forward is that **attribution matters more than cleanliness**. This run is useful because it rules out a casual “probably equivalent” assumption: endpoint/fallback changes can interact with generation behavior in ways that look like planning failure, constraint failure, or silent non-completion. The next experiment should focus on isolating whether the regression comes from:
1. `right.codes` response behavior,
2. fallback interaction,
3. timeout/termination handling,
4. or some side effect of the fresh directory setup.

Until proven otherwise, I would treat this as a **generation-path regression**, not a retrieval problem.
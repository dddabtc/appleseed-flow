### Post-experiment reflections: `smoke5-subagent-smoke`

**1. Initial expectation**  
I expected the per-task reconstruction fix to preserve lifecycle completion end-to-end, especially in reject paths. The goal was not necessarily a big score jump on such a small smoke run, but at minimum I expected analysis, gate, and finalize to complete cleanly and for the change to reduce the chance of lifecycle-related breakage.

**2. What actually happened**  
The lifecycle objective appears to have been met: the run completed through analysis/gate/finalize even though the gate verdict was **REJECT**. So the infrastructure-level hypothesis looks directionally supported.  
However, benchmark performance did not improve: score fell from **0.91 to 0.80**. With only **n=5**, that drop is effectively a one-task swing, so I don’t think it supports a strong regression claim. The only observed failure was still a **DAG violation** on `transfer_funds_v0`, caused by checking only one of the two required usernames before executing the transfer.

**3. What was surprising or unexpected?**  
What surprised me is that the task was **functionally completed** yet still failed because the execution structure was wrong. That means the system can now survive the lifecycle path, but still violate prerequisites in a subtle way. In other words, reconstruction may have helped orchestration robustness without fixing compliance with task dependency structure.  
I was also struck by how little the score delta tells us here: the headline number looks worse, but the failure mix is basically unchanged and the signal is explicitly weak.

**4. What would I do differently?**  
I would stop using this tiny smoke run to infer quality movement beyond lifecycle validation. For the next step, I’d run a **targeted DAG-sensitive validation set**, especially `transfer_funds`-style tasks, and explicitly test whether both prerequisite username checks are preserved before transfer execution. I’d also add instrumentation or assertions around prerequisite verification so the failure is caught earlier than final DAG validation.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that **lifecycle completion and task-graph correctness are separate success criteria**. This experiment gives some evidence that reject-path completion is more robust, but it does not show that task reconstruction preserves all required branches. Next experiment should focus narrowly on enforcing and validating multi-branch prerequisites, rather than reading too much into the overall score from a 5-task smoke run.
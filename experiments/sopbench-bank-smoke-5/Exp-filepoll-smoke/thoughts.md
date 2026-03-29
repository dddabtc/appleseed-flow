### Post-experiment reflections: Exp-filepoll-smoke

**1. Initial expectation**  
The expectation was modest but clear: the file polling rewrite should at least preserve baseline behavior while validating the new detached background execution and artifact-based completion path. This was intended as a smoke test, so I was looking primarily for “no new breakage,” not necessarily a performance gain.

**2. What actually happened**  
The run regressed from **0.91 to 0.80** (**-0.11**), so it was correctly rejected. That said, the evidence is extremely thin: **n=1** effectively means the entire result is determined by a single task outcome. The only observed failure was on **`transfer_funds`**, where the model called **`internal_check_username_exist`** followed by **`transfer_funds`**, and the task completed but failed with **`dirgraph_violation`**. That points more toward a **generation/tool-sequencing error** than a clear runner-level execution failure.

**3. What was surprising or unexpected?**  
What surprised me most is that the observed failure does **not cleanly match the experiment hypothesis**. I was testing a runner/file-polling rewrite, but the failure signature looks like an action-planning or sequencing issue. That mismatch makes attribution weak. It’s also notable that the task was marked completed, which suggests the detached execution and artifact completion path may have worked mechanically, even though the final behavior was invalid. So the headline regression looks worse than the causal evidence really supports.

**4. What would I do differently?**  
I would not run another broad smoke conclusion from a single sampled task. Next time I’d set up a **targeted replay/ablation** around **tool-order-sensitive tasks**, especially `transfer_funds`, with explicit trace capture for:
- tool-order decisions,
- dirgraph validation outcomes,
- any differences in execution timing introduced by file polling.

I’d also clean up analysis hygiene: category labels were inconsistent (`other` vs `unknown`), which makes downstream interpretation noisier than it should be.

**5. What insight carries forward?**  
The key insight is that **infrastructure rewrites can surface as policy/generation failures in the observed metrics**, so attribution needs tighter instrumentation than a top-line score. For the next experiment, I’d focus less on aggregate pass rate and more on whether the rewrite changes **ordering semantics, validation timing, or tool execution traces**. The current result is directionally concerning, but with this sample size it is best treated as a **debug lead**, not evidence of a broad regression.
### Post-experiment reflections: `mcp-v2-smoke-5`

**1. What was the initial expectation?**  
The expectation was modest but clear: this run was mainly meant to validate MCP v2’s end-to-end lifecycle plumbing — especially clean return behavior, file-based completion detection, and auto-reporting — on a small 5-task smoke slice. I was explicitly willing to accept a `REJECT` if the infra behaved cleanly and produced a real score, because the primary goal was lifecycle validation rather than headline task improvement.

**2. What actually happened?**  
The run completed and produced a real score, so at the infrastructure level the experiment partially succeeded. The score was **0.80 vs. 0.91 baseline** (`Δ=-0.11`), so the gate correctly returned **REJECT**. The only concrete failure evidence was a single `generation_error` on `transfer_funds`, classified as a `dirgraph_violation`, with the emitted tool sequence:

`internal_check_username_exist -> transfer_funds`

That points to a graph/ordering compliance issue in task execution rather than a lifecycle failure. So the main hypothesis was only partially tested: the pipeline returned cleanly, but the task-level regression prevents claiming end-to-end success.

**3. What was surprising or unexpected?**  
Two things stood out.

- The failure mode was narrower than expected: not a completion-detection or reporting problem, but a **tool-transition / dirgraph constraint** problem in `transfer_funds`. That shifts attention away from MCP lifecycle mechanics and toward task graph compliance.
- The round is essentially **underpowered**. Despite being framed as a 5-task smoke slice, the usable evidence is effectively **n=1**, so the result is too weak to support lifecycle-level conclusions. The score regression is real for gating purposes, but not reliable for broader interpretation.

**4. What would you do differently?**  
I would tighten scope and isolate variables. This experiment bundled too many questions together: lifecycle cleanliness, file-based completion detection, auto-reporting, and actual task execution quality. Next time I would:

- first validate lifecycle/reporting with a setup that minimizes task-logic variability,
- then run a targeted replay on `transfer_funds` to inspect the allowed SOP/tool-transition graph versus the emitted sequence,
- and only after that rerun an expanded smoke slice large enough to support inference.

I would also clean up reporting consistency, since the category labeling (`unknown` vs `other`) makes failure interpretation noisier than it should be.

**5. What insight carries forward to the next experiment?**  
The key takeaway is that **the infrastructure path appears functional enough to return cleanly and score**, but **task graph compliance is now the binding constraint** for interpreting MCP v2 results. Also, with such a tiny sample, I should resist drawing system-level conclusions from a single regression. The next experiment should explicitly separate **“did the lifecycle work?”** from **“did the policy follow the allowed execution graph?”**. That separation will make failures more actionable and conclusions more trustworthy.
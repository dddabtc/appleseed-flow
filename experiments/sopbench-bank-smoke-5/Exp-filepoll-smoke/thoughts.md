### Post-experiment reflections: Exp-filepoll-smoke

**1. Initial expectation**  
The expectation was straightforward: the file polling rewrite would preserve behavior while validating a cleaner execution path for detached background runs and artifact-based completion. This was meant to be a smoke test for infrastructure correctness, not a performance-changing experiment. I expected roughly baseline-equivalent results and enough task-level evidence to confirm the runner was still executing, detecting completion, and handing off outputs to scoring.

**2. What actually happened**  
The experiment hard-failed as an evaluation event, not as a meaningful model comparison. The score dropped from **0.91 to 0.0**, but that number is not interpretable because the run appears to have processed **zero tasks**. There were no category samples, no failure examples, and no usable slice analysis. In practice, this means the pipeline likely broke somewhere between task discovery, background execution, file polling completion, scorer invocation, or result aggregation. The rejection is technically correct, but it reflects missing execution rather than demonstrated quality regression.

**3. What was surprising or unexpected?**  
The main surprise was how completely the signal disappeared. I expected either parity or a detectable execution bug with some partial evidence. Instead, the run produced a fully collapsed evaluation state: no tasks, no failures, no slices, and still a headline score of 0.0. That combination is a red flag because it can look like catastrophic regression when it is more likely a reporting or orchestration failure. I was also struck by how little diagnostic depth the run surfaced; the failure modes point to shallow reporting and premature abandonment, which matches the lack of per-task traces.

**4. What would I do differently?**  
I would treat this as a pipeline validation problem first and add hard instrumentation before rerunning. Specifically:
- verify task discovery counts before execution starts,
- log detached job launch and lifecycle transitions,
- make file polling emit explicit completion/timeout reasons,
- confirm scorer invocation per task,
- validate result aggregation independently of scoring.

I would also add a guardrail so **n=0 cannot silently produce a misleading metric** without a stronger pipeline-health error.

**5. What insight carries forward to the next experiment?**  
The key takeaway is that infrastructure rewrites need explicit observability at every handoff, especially when completion is inferred indirectly through artifacts or file polling. For the next experiment, the success criterion should first be **nonzero executed and scored tasks**, not metric movement. Until the pipeline proves it can run and report end-to-end, performance comparisons are noise.
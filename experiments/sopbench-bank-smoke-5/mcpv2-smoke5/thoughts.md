### Post-experiment reflections: `mcpv2-smoke5`

**1. Initial expectation**  
The expectation was modest: since there were **no code changes**, this run was meant to confirm that the end-to-end evaluation lifecycle still worked across **5 representative bank variants**. I expected a near-baseline result and, more importantly, evidence that task discovery, execution, scoring, and aggregation were all functioning.

**2. What actually happened**  
The run reported a **score of 0.0** against a **0.91 baseline** (`Δ=-0.91`), which would normally look like a severe regression. But the key detail is that **total tasks executed was 0**. That means the score is not supported by any completed evaluations, so this was not a meaningful model result. In practice, the experiment validated very little beyond the fact that the reporting path can emit a rejection even when no samples ran.

**3. What was surprising or unexpected?**  
The most surprising part was not the bad score itself, but how **cleanly an empty evaluation propagated into a hard reject**. That points to a gap in the evaluation plumbing or guardrails: the system allowed a numerically catastrophic outcome to be surfaced without making it obvious that **n=0 invalidates the comparison**. I also expected at least some slice or failure detail from five variants, but there was none because nothing actually executed.

**4. What would I do differently?**  
I would treat this kind of smoke test as a **pipeline validation first, metric check second**. Concretely:
- add a precondition that fails fast if **task count is zero**,
- log task discovery/loading counts per bank variant,
- verify scorer invocation and result aggregation before looking at top-line metrics,
- make `n=0` produce an **invalid run** rather than a score of `0.0`.

That would have turned this from a misleading regression signal into a clear execution issue immediately.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that **execution validity has to be established before performance can be interpreted**. This run does not say anything about model quality or true regression; it says the smoke harness needs stronger checks around task discovery and reporting. The next experiment should be a rerun with a confirmed non-empty task set, and only after that should I look at score deltas or failure categories.
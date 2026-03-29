### Post-experiment reflections: `mcpv2-smoke5`

**1. Initial expectation**  
This was meant to be a low-risk control run: no code changes, just a smoke validation of end-to-end lifecycle plumbing across five representative bank variants. The expectation was that the score would stay roughly in line with baseline (~0.91) and mainly confirm that the evaluation path was healthy.

**2. What actually happened**  
The run came back with a score of **0.0** versus a **0.91 baseline** (`Δ=-0.91`), which triggered a rejection. But the key detail is that **total_tasks=0**. That means the run did not produce a meaningful measurement at all. There were no executed tasks, no failure slices, and no task-level evidence supporting the apparent drop. So the result looks like an evaluation integrity problem, not a model behavior change.

**3. What was surprising or unexpected?**  
The biggest surprise was how severe the reported regression looked despite there being **no underlying task execution**. A complete collapse to 0.0 would normally suggest a major system break, but here it appears to be shallow reporting or run formation failure rather than an actual performance event. It’s a good reminder that aggregate metrics can be misleading when accounting breaks upstream.

**4. What would I do differently?**  
I would add explicit preconditions to the smoke workflow so the run is marked invalid, not scored, when task count is zero. Before trusting the metric, I’d verify:
- shard selection is non-empty,
- data/config loading succeeded,
- the pipeline did not abort before execution,
- scorer aggregation handles empty runs safely,
- baseline and current run are formed comparably.

In practice, I’d re-run only after confirming non-zero task formation in logs.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that **evaluation health checks need to precede metric interpretation**. For smoke tests especially, “did tasks actually run?” is more important than the headline score. The next experiment should focus first on run integrity and observability; only once execution is confirmed should we use the score to reason about regression or improvement.
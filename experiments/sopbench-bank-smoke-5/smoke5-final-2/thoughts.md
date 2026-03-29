### Post-experiment reflections: `smoke5-final-2`

**1. Initial expectation**  
The expectation was straightforward: after fixing the runner artifact path, the MCP lifecycle should complete cleanly against the atlas-flow artifact layout, and the smoke run should at least validate end-to-end compatibility. I also expected the result to be comparable to baseline, or at minimum interpretable enough to tell whether the path fix resolved the lifecycle issue.

**2. What actually happened**  
We got a reported score of **0.80 vs. 0.91 baseline** (**-0.11**), which triggered a reject. But the more important outcome is that the run appears to have had **`total_tasks=0`**, so there was effectively **no evaluable sample** behind that score. That means the headline regression is not trustworthy as product signal. In practice, this was less a model or workflow validation run and more a sign that the evaluation/accounting pipeline is still not sound for this artifact layout.

**3. What was surprising or unexpected?**  
The biggest surprise was that the system emitted a nontrivial score despite **zero tasks**. That strongly suggests a bookkeeping or scoring-path issue, not just a performance regression. I also expected the artifact path fix to either unlock a normal run or fail more explicitly. Instead, it produced an ambiguous state: nominal completion signal, unusable evidence.

**4. What would I do differently?**  
I would treat this as a **pipeline verification** step first, not a performance experiment. Before comparing against baseline, I’d add hard guards around:
- non-zero task count,
- artifact discovery sanity checks,
- explicit per-stage lifecycle completion markers,
- score suppression when evaluation population is empty.

I’d also require per-category outputs and a few failure samples before accepting any score as decision-quality.

**5. What insight carries forward to the next experiment?**  
The key takeaway is that **evaluation integrity is now the bottleneck**. Until the atlas-flow artifact layout reliably produces a real task set and valid accounting, score movement is mostly noise. The next experiment should focus on proving that the pipeline is actually evaluating work—only then will lifecycle and regression conclusions mean anything.
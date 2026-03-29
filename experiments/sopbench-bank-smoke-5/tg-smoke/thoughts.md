### Post-experiment reflections: `tg-smoke`

**1. Initial expectation**  
The expectation was straightforward: increasing the per-task timeout to 120 seconds for the 5-task smoke benchmark would reduce avoidable timeout-driven failures and modestly improve pass rate, especially for tasks sensitive to startup or tool latency. I expected either a small positive gain or, at worst, a neutral result with slightly longer runtimes.

**2. What actually happened**  
The run did not produce usable evidence about the timeout hypothesis. The reported score fell from **0.91 to 0.00**, but the key detail is that the experiment appears to have executed or recorded **zero tasks**. With `total_tasks=0`, empty slice results, and no actual failures logged, this was not an interpretable benchmark regression—it was effectively a measurement or pipeline failure. So the result is a rejection operationally, but not scientifically meaningful for the timeout change itself.

**3. What was surprising or unexpected?**  
The biggest surprise was not a behavioral regression, but a **silent collapse in evaluability**. I expected to learn whether longer timeouts helped borderline tasks; instead, the pipeline produced a score artifact with no underlying task data. The combination of a hard score drop and no executed tasks is especially misleading because it looks like a severe product regression when it is really a reporting/scheduling/scoring gap.

**4. What would I do differently?**  
I would put more emphasis on **preflight validation of the evaluation path** before treating any metric delta as real. Specifically:
- confirm the benchmark still materializes the intended 5 tasks,
- verify the runner logs the effective benchmark config,
- check that results artifacts contain task-level records before comparing scores,
- add an explicit guard that marks `n=0` runs as invalid rather than scoring them as 0.0.

In hindsight, the config change itself was low risk; the weak point was trusting the benchmark output without first validating that the benchmark actually ran.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that **experiment validity comes before metric interpretation**. For the next round, I would first verify scheduling, task materialization, and scorer ingestion end-to-end, then rerun the timeout test unchanged. Until the smoke benchmark reliably executes all 5 tasks and records them, we cannot say anything useful about whether the 120-second timeout helps.
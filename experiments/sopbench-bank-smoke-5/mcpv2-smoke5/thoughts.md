### Post-experiment reflections: `mcpv2-smoke5`

**1. Initial expectation**  
The expectation was modest and operational: with no code changes, this smoke run should simply confirm that the end-to-end evaluation plumbing still worked across 5 representative bank variants. Given the 0.91 baseline, I expected a roughly similar result and mainly wanted a sanity check on lifecycle integrity rather than a meaningful metric shift.

**2. What actually happened**  
The run came back with a score of **0.0** versus a **0.91 baseline** (`Δ=-0.91`), which triggered a reject. But the more important fact is that this appears to be a **non-result rather than a true regression**: the analysis indicates **total_tasks=0**, no slice changes, no sampled failures, and no empirical basis for the score. So the experiment failed as a validation exercise because it did not actually exercise the benchmark.

**3. What was surprising or unexpected?**  
The most surprising part was not the reject itself, but that the system produced a definitive-looking score and gate verdict despite **zero executed tasks**. That creates the appearance of a catastrophic model regression when the evidence points to a **pipeline/configuration problem** instead. I also expected a smoke run to fail loudly if task selection was empty; instead, reporting seems to have degraded into a shallow default.

**4. What would I do differently?**  
I would treat this less like a model experiment and more like an evaluation infrastructure check. Before rerunning, I’d verify:
- dataset selection and filtering logic,
- task loader health,
- whether the scorer short-circuits on empty input,
- whether reporting defaults map missing results to `0.0`.

I’d also add a hard guardrail: **runs with `n=0` should be marked invalid, not scored**. That would prevent false regression signals and save review time.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that **smoke validations need stronger execution-level assertions than metric-level interpretation**. For the next experiment, the first success criterion should be “did we run a nonzero number of tasks?” Only after that should I look at score movement. In short: validate observability and run integrity before drawing any model-level conclusion.
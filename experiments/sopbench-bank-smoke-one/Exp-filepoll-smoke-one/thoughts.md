### Post-experiment reflections: Exp-filepoll-smoke-one

**1. Initial expectation**  
I expected this to be a basic validation of the two-mode runner strategy: prefer clean exit-based completion, and only fall back to file polling when exit behavior was insufficient. The hope was that this would preserve correctness while improving robustness, and that any gain over the 0.91 baseline would reflect real validation of the approach.

**2. What actually happened**  
The reported score moved from **0.91 to 1.0** (+0.09), which looks strong on paper, but the run had **total_tasks = 0**. That means there was no evaluable sample behind the metric. In practice, this was not a successful validation of the hypothesis; it was a reporting artifact or pipeline issue masquerading as improvement. There is no slice-level evidence, no failure distribution to inspect, and no basis for attributing anything to the two-mode runner design.

**3. What was surprising or unexpected?**  
The most surprising outcome was a **perfect score with no tasks evaluated**. That is a red flag, not a win. It suggests the metric may have defaulted on an empty set, or the evaluation/reporting path failed silently. It was also notable how easily a superficially positive delta could have been misread as progress. The detected failure modes—especially **multi-variable confusion** and **shallow reporting**—fit that pattern.

**4. What would I do differently?**  
First, I would treat evaluation integrity as part of the experiment itself, not as a downstream assumption. Before looking at score deltas, I would verify that:
- the evaluation set is non-empty,
- task counts are recorded correctly,
- the metric is defined for empty inputs and does not silently produce misleading outputs,
- the report includes per-slice counts and sample sizes.

I would also isolate variables more strictly. This run does not let me separate runner behavior from evaluation plumbing, so the setup was too permissive for a clean conclusion.

**5. What insight carries forward to the next experiment?**  
The main takeaway is simple: **a numeric improvement is meaningless without valid sample support**. For the next experiment, I need a rerun on a real evaluation set with enough observations to support both overall and slice-level claims—ideally **n ≥ 30 per key slice**. More broadly, this reinforced that smoke tests need guardrails against empty-set success conditions; otherwise they reward the appearance of progress instead of actual validation.
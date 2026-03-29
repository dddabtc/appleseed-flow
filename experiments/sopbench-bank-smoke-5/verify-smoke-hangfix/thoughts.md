### Post-experiment reflections: `verify-smoke-hangfix`

**1. Initial expectation**  
I expected this run to tell us whether the subprocess-completion escape hatch fixed the outer-lifecycle hang: specifically, whether the outer verify flow now cleanly returns once the inner work completes. Since this was a 5-task smoke rerun, the goal was less “prove improvement” and more “confirm the lifecycle no longer gets stuck.”

**2. What actually happened**  
The run scored **0.80 vs 0.91 baseline** (**-0.11**), so it failed the gate. But the result is not very informative for the lifecycle hypothesis. The observed failures were the same two **DAG-compliance** failures we were already seeing:

- `apply_credit_card`: inserted an unrelated non-graph tool (`get_bank_maximum_loan_amount`) before the terminal action.
- `transfer_funds`: satisfied only one prerequisite branch before acting, even though the graph required both branches.

So the run completed, but it didn’t generate evidence that clearly supports or falsifies the hang-fix hypothesis. The measured regression looks more like small-sample noise or benchmark composition drift than a real lifecycle effect.

**3. What was surprising or unexpected?**  
The biggest surprise was the mismatch between the **headline score drop** and the **lack of slice movement**. Failure count and failure categories were effectively unchanged, yet the aggregate metric regressed. That makes me distrust the top-line number here as evidence about the change under test.  

Also notable: after 17 consecutive rejects, the failures are still concentrated in the same DAG-violation mechanisms. That suggests we’re spending experimental budget around the edges while the dominant error source remains untouched.

**4. What would I do differently?**  
I would not use another tiny general smoke run to evaluate this hypothesis. Instead I’d separate concerns:

- **Lifecycle validation:** add direct instrumentation/assertions around outer-return behavior after inner completion, so we can test the hang-fix explicitly rather than infer it from task score.
- **Task-quality validation:** independently address the persistent DAG issues:
  - hard-filter non-graph tools during graph-constrained execution
  - enforce full satisfaction of all prerequisite branches before terminal actions

Then rerun on a **larger DAG-focused sample**, where changes in those mechanisms would actually be measurable.

**5. Insight to carry forward**  
The main takeaway is that this experiment did **not** meaningfully test the stated hypothesis. The dominant signal is still DAG-compliance failure, not lifecycle behavior. Going forward, I should avoid reading causal meaning into weak, tiny-sample score movement and instead design experiments that isolate the mechanism under test.
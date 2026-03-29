### Post-experiment reflections: `debug-rerun-check`

**1. Initial expectation**  
The expectation was modest: a debug rerun should at least hold baseline behavior steady, or clarify whether the prior issues were noise. I was not expecting a big gain, but I did expect cleaner execution traces and no obvious regression on such a small run.

**2. What actually happened**  
The run underperformed baseline: **0.80 vs 0.91** (`Δ=-0.11`), so it was a clear reject. That said, the sample is tiny (**n=5**), so the score drop is only weak evidence of a true round-level regression. Qualitatively, the failures were tightly concentrated: both observed failures were **DAG violations**, not broad capability failures. Concretely:
- In `apply_credit_card`, the agent inserted an unrelated tool (`get_bank_maximum_loan_amount`) even though the graph did not require it.
- In `transfer_funds`, the agent satisfied only one of two prerequisite branches, then executed the terminal action too early.

So the experiment did not show general degradation; it exposed that graph compliance remains brittle in two specific ways: **tool contamination** and **incomplete prerequisite coverage**.

**3. What was surprising or unexpected?**  
What surprised me most was how narrow the failure pattern was. Even though the aggregate score fell, the errors were not diverse—they were both the same category with two concrete mechanisms. That is actually useful. Another surprise is that this was a “debug rerun,” yet it still produced a retrieval/planning contamination error; I would have expected rerun conditions to reduce that kind of stray tool insertion. Also, the slice metrics were flat, which means the overall drop is hard to localize confidently from the current breakdown.

**4. What would I do differently?**  
I would stop making broad prompt-level changes and instead add a **pre-execution DAG validator**:
- reject tool calls that are not on an allowed graph path,
- verify all required prerequisite branches are satisfied before allowing the final action.

I would also rerun on a **larger DAG-targeted suite**, because with only five tasks it is too easy to overinterpret one extra failure. If I want signal, I need more DAG-sensitive examples, not another generic rerun.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that the problem is not “overall reasoning quality”; it is **execution discipline against graph constraints**. The next experiment should be framed around DAG hardening, specifically guarding against:
1. irrelevant tool insertion during planning/retrieval, and  
2. premature terminal actions when parallel prerequisites are only partially satisfied.

That is a much sharper next step than continuing to iterate on general debugging prompts.
### Post-experiment reflections: `mcpv2-smoke5`

**1. Initial expectation**  
I expected this run to validate the artifact-path fix end-to-end: after completion, MCP v2 should correctly read inner atlas-flow results, and the smoke-5 score should at least hold steady relative to baseline. This was meant to be a sanity check, not a search for new failure modes.

**2. What actually happened**  
The run completed, but the outcome did not support the hypothesis. Score dropped from **0.91 to 0.80** (`Δ = -0.11`), so the gate correctly rejected it. More importantly, the observed failures were **not about artifact-path handling**. Both failures were **DAG compliance violations**:

- **`apply_credit_card`**: the agent inserted an irrelevant tool (`get_bank_maximum_loan_amount`) between a valid prerequisite check and the final action.  
- **`transfer_funds`**: the agent acted after satisfying only one of two required prerequisite branches.

So the dominant issue appears to be retrieval/planning behavior around graph compliance, not the path fix itself.

**3. What was surprising or unexpected?**  
The biggest surprise was that the artifact-path fix was essentially not the story here. I went in expecting either confirmation that the fix worked or a direct failure of result reading; instead, the run exposed **two different manifestations of the same underlying DAG-traversal weakness**:

- **retrieval noise**: adding a non-graph tool that should never have been considered
- **retrieval miss**: failing to cover all required prerequisite branches before acting

That convergence is useful. Even with only **n=5** and weak signal, both failures pointing at graph compliance is more informative than a random mix of unrelated errors.

**4. What would I do differently?**  
I would stop treating the artifact-path fix as the main lever and instead tighten the planner/retriever around graph constraints:

- **Filter candidate tools by the active DAG** so unrelated tools cannot be inserted.
- **Add explicit prerequisite-coverage checks** for AND/OR structures before action execution.
- **Rerun on a larger eval set**, because with 5 tasks every miss is oversized and all slice conclusions are unreliable.

I’d also separate concerns more cleanly: if the goal is validating artifact-path correctness, I should use instrumentation or a narrower test that isolates result-reading from planning quality.

**5. What insight carries forward?**  
The key takeaway is that **successful run completion is not the same as correct graph-grounded execution**. The artifact-path fix may be fine, but it is currently masked by a more important weakness: MCP v2 still lacks robust enforcement of DAG-constrained action selection and prerequisite completion. The next experiment should focus on **graph-constrained retrieval/planning**, then revisit end-to-end validation once that layer is stable.
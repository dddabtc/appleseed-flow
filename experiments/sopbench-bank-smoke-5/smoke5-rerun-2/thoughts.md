### Post-experiment reflections: `smoke5-rerun-2`

**1. What was the initial expectation?**  
The expectation was straightforward: if the smoke failures were mostly caused by MCP server startup/readiness taking too long, then doubling only the MCP readiness timeout should reduce early connection/init failures without affecting downstream task behavior. This was meant to be a tightly scoped change with a clean causal read.

**2. What actually happened?**  
The run underperformed versus baseline: score dropped from **0.91 to 0.80** (**-0.11**). More importantly, the only observed failure was **not** a startup or readiness failure. The failed task, `transfer_funds`, successfully accessed tools (`internal_check_username_exist`, `transfer_funds`) and then failed with a **`dirgraph_violation`** at the **generation/planning stage**. So the experiment did not actually test the hypothesis in a meaningful way on this sample.

**3. What was surprising or unexpected?**  
What surprised me was not just the regression, but the mismatch between the intervention and the observed failure mode. The system got past startup, initialization, and tool access, which means the timeout change likely had no bearing on the failure we saw. That makes this run weakly diagnostic: it neither supports nor cleanly falsifies the startup-timeout hypothesis. Also, the sample size was effectively **n=1**, so the score movement looks large but is not reliable.

**4. What would you do differently?**  
I would avoid drawing conclusions from a run this small. Next time I would make sure the experiment is instrumented around the exact mechanism being tested:  
- MCP boot time  
- readiness wait duration  
- first successful tool-call latency  
- connection/init error counts  
- timeout-triggered failures specifically  

I would also inspect the `transfer_funds` trace separately, because that failure looks like an action-order/policy constraint issue, not an infrastructure readiness issue. In other words, I’d split infra-hypothesis testing from task-planning debugging instead of letting one muddy the other.

**5. What insight carries forward to the next experiment?**  
The main carry-forward insight is that **a narrowly scoped config change is only useful if the observed failures actually hit that code path**. Here, they didn’t. So the next experiment needs both **larger sample size** and **failure-mode-specific instrumentation**; otherwise we risk learning nothing from cleanly executed but weakly informative runs. The timeout hypothesis remains plausible, but this run did not provide evidence for it.
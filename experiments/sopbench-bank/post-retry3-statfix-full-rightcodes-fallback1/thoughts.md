### Post-experiment reflections: `post-retry3-statfix-full-rightcodes-fallback1`

**1. Initial expectation**  
I expected this run to be cleaner and a bit more robust than prior rounds. The combination of request-level retries in `experiment-mcp` and the periodic-report contamination fix was supposed to reduce avoidable LLM-call failures and make the monitoring output more trustworthy. Using `right.codes` with `apiport` fallback also seemed likely to smooth over provider instability.

**2. What actually happened**  
The topline moved in the right direction: score improved from **0.91 to 0.9254** (**+0.0154**), which is roughly **2 extra successes out of 134**. So the experiment did help, at least directionally.  
That said, the evidence is weak. The run changed multiple things at once, so I can’t say whether the gain came from retries, the stat fix, provider fallback, or some interaction among them. Also, the failure picture is not cleaner than I hoped: sampled failures still cluster around **generation/tool-call issues**, and **`get_loan`** stands out as a repeated hotspot across **three different stages** (`generation_error`, `data_gap`, `retrieval_miss`). We also saw regressions in **`pay_loan`** and **`transfer_funds`**.

**3. What was surprising or unexpected?**  
The main surprise is that the **score improved while reported failures also increased** relative to the previous round. That mismatch suggests either accounting differences, incomplete failure visibility, or benchmark-composition effects. I also didn’t expect `get_loan` to fail in such heterogeneous ways; that looks less like one isolated bug and more like a task with unstable behavior across the pipeline.  
Another disappointing surprise was that instrumentation still isn’t reliable enough: at least one sampled failure has **null reason/error**, which makes root-cause analysis much harder than it should be.

**4. What would I do differently?**  
I would not bundle these changes again. The next step should be a **controlled ablation**:
- retries on / stat fix off  
- retries off / stat fix on  
- ideally hold provider routing constant too  

I’d also prioritize **task-level debugging before another broad benchmark**, especially for:
- **`get_loan`** first, because it shows the clearest repeated instability  
- **`pay_loan`** and **`transfer_funds`**, focusing on **incorrect/invalid tool-call formation**

Finally, I’d fix the missing failure instrumentation before trusting another round’s analysis.

**5. Insight to carry forward**  
The important carry-forward is that **small aggregate gains are not enough when attribution is confounded and failure reporting is shallow**. This run is encouraging, but not explanatory. The next experiment should optimize for **causal clarity**, not just a slightly better score. The strongest practical lesson is that **task-specific instability—especially around tool use—still dominates residual failures**, and that’s likely where the next real gains will come from.
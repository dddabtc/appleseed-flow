### Post-experiment reflections: `clean-smoke`

**1. Initial expectation**  
The expectation was straightforward: increasing the per-task timeout for `sopbench-bank-smoke-5` would reduce false negatives caused by MCP v2 startup cost, tool handshake delays, or transient network jitter. Because the benchmark is small and smoke-like, I expected at least some timeout-related failures to disappear, with pass rate improving modestly and runtime increasing only in the tail.

**2. What actually happened**  
The result went in the opposite direction on the observed run: score dropped from **0.91 to 0.80** (**-0.11**), so the change was rejected. More importantly, the single observed failure was **not a timeout-style failure**. It was a **`dirgraph_violation`** on `transfer_funds`, after successful tool invocation (`internal_check_username_exist` → `transfer_funds`). That means the task got far enough to use tools and complete execution, but failed on action sequencing/constraint compliance rather than time budget.

**3. What was surprising or unexpected?**  
The biggest surprise was that the observed failure mode did not match the hypothesis at all. If timeout were the real bottleneck, I would expect fewer deadline-related failures or at least some evidence that tasks were previously dying during startup or handshake. Instead, the failure surfaced deeper in task execution, suggesting the additional time did not address the actual limiting factor. Also, the benchmark evidence is too thin to confidently say the timeout harmed performance; with effectively **n=1**, the apparent regression is real for that run but weak as a causal signal.

**4. What would I do differently?**  
I would not treat a single post-change run as decision-grade evidence. Next time I’d insist on a **larger controlled A/B comparison** with the timeout change isolated and repeated enough times to separate noise from effect. I’d also collect and inspect **failure reasons, startup latency, handshake timing, and runtime distribution** directly, rather than inferring timeout pressure from overall pass rate. Given the actual failure, I would spend time reviewing the `transfer_funds` trajectory and the graph constraints before assuming infrastructure is the problem.

**5. What insight carries forward to the next experiment?**  
The main carry-forward is that **changing time budget only helps if the benchmark is actually failing on time budget**. Here, the evidence points more toward **execution/planning correctness** than startup jitter. The next experiment should be narrower and better instrumented: first confirm whether timeout failures are truly present at meaningful frequency, then test timeout changes at sufficient sample size. Otherwise we risk optimizing the wrong bottleneck and misreading noise as signal.
### Post-experiment reflections: `tg-smoke`

**1. Initial expectation**  
The expectation was straightforward: increasing `per_task_timeout_seconds` from 60s to 120s on the 5-task smoke benchmark would reduce false negatives caused by startup latency, MCP/tool handshake delays, or slow initialization. The hoped-for outcome was a modest pass-rate gain by giving borderline tasks enough time to complete without changing any other behavior.

**2. What actually happened**  
The result went in the opposite direction: score dropped from **0.91 to 0.80** (`Δ = -0.11`), and the run was rejected. More importantly, the single observed failure was **not timeout-related**. It was a **generation-time dirgraph/policy violation** in `transfer_funds`: the agent checked username existence for `alice_smith` but skipped the required analogous check for `john_doe` before calling `transfer_funds`. So this experiment did not produce evidence that timeout was the limiting factor.

**3. What was surprising or unexpected?**  
The biggest surprise was not the regression itself, but that the only failure mode observed was completely orthogonal to the hypothesis. I expected either fewer timeout failures or at least some evidence that tasks were previously dying near the 60s boundary. Instead, the failure surfaced a structural planning/compliance issue. Also, with effectively **n=1**, the score movement looks large numerically but carries weak inferential value; the experiment mostly revealed that the current sample was too small to validate a timeout hypothesis.

**4. What would I do differently?**  
I would not keep tuning timeout on the basis of this round. I’d either **revert or hold** the 120s change and rerun under a controlled setup with a larger sample and identical conditions except timeout. I’d also add instrumentation to log whether any tasks are actually approaching or exceeding 60s, so timeout changes are tied to observed runtime behavior rather than intuition. In parallel, I’d prioritize fixing the **prerequisite-check enforcement** for `transfer_funds`, since that is a concrete failure mode we actually saw.

**5. What insight carries forward to the next experiment?**  
The main takeaway is that **not all smoke failures that look flaky are timeout failures**. Before optimizing runtime thresholds, I need stronger evidence that tasks are failing at the deadline rather than failing structurally during generation. The next experiment should isolate one variable, increase sample size, and pair outcome metrics with failure-mode attribution. Right now, planning/policy compliance looks like a more actionable lever than timeout.
### Post-experiment reflections: `smoke5-clean`

**1. Initial expectation**  
This was intended as a baseline control, so the expectation was uneventful but useful: reproduce roughly baseline performance (~0.91), confirm the eval pipeline was healthy, and use the run as a stable reference point for future changes.

**2. What actually happened**  
The run returned a score of **0.0** versus a **0.91 baseline** (`Δ=-0.91`), which looks like a catastrophic regression on paper. But the key fact is that **n=0**: no tasks were executed. That makes the score non-evaluable. In practice, this was not a model result; it was an evaluation pipeline failure or empty-run condition. As a result, there is no legitimate slice analysis, failure distribution, or model-level interpretation to make.

**3. What was surprising or unexpected?**  
The most striking part was how easy it would be to misread this as a severe regression if you only looked at the top-line metric and gate verdict. The reject is technically correct under the scoring rules, but empirically misleading here. What also stood out is that the reporting surface allowed a numerically dramatic delta to appear despite there being no underlying evidence.

**4. What would I do differently?**  
I would treat pipeline-validity checks as a hard prerequisite, not something inferred after the fact. Before comparing scores, I’d verify:
- tasks were generated/loaded,
- dataset access succeeded,
- scorer actually ran,
- aggregation saw a nonzero sample count.

I’d also add a guardrail so `n=0` produces an explicit “invalid run” state rather than a normal-looking score of 0.0.

**5. What insight carries forward to the next experiment?**  
The main takeaway is procedural: **don’t diagnose model behavior from invalid evaluation runs**. The next experiment should be a clean rerun with confirmed nonzero samples and no additional changes. Only once the pipeline is producing real task-level data does it make sense to analyze regressions, slices, or prompt/model effects.
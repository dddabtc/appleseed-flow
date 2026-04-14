# Autoresearch Experiment Spawn Template

Copy this entire block as the `task` parameter for `sessions_spawn`.
Replace `{{EXPERIMENT_NAME}}` with the actual name (e.g. R7v9).
Replace `{{HYPOTHESIS_DESCRIPTION}}` with what you're testing.

---

```
Run autoresearch experiment {{EXPERIMENT_NAME}} for SOPBench bank domain.

## MANDATORY: Read methodology first
1. Read ~/clawd/appleseed-flow/DESIGN_AUTORESEARCH_SOPBENCH.md — understand the full architecture
2. Read ~/clawd/appleseed-flow/experiments/sopbench-bank/CURRENT_STATUS.md — know where we are
3. Read ~/clawd/appleseed-flow/experiments/sopbench-bank/RESULTS.md — know all prior results

## Fill in design.md BEFORE running
Write the experiment design in experiments/sopbench-bank/{{EXPERIMENT_NAME}}/design.md:
- Problem: what specific issue are we fixing?
- Hypothesis: {{HYPOTHESIS_DESCRIPTION}}
- Approach: what code changes?
- Expected outcome: predicted score and delta

(run-experiment.sh creates the file via preflight; you just need to fill it in)

## Make code changes
- Read previous experiment failures in detail
- Design fix, implement, run tests (all must pass)
- Git commit with clear message

## Run the experiment via run-experiment.sh (MANDATORY — never invoke autoresearch directly)

```bash
bash ~/clawd/appleseed-flow/scripts/run-experiment.sh {{EXPERIMENT_NAME}}
```

This single command handles EVERYTHING:
- Preflight (creates dirs, templates) — aborts if it fails
- Saves git diff automatically
- Runs autoresearch with correct defaults
- Collects logs and generates skeleton summary.json
- Runs postflight validation
- Prints final summary

To override defaults, pass extra args:
```bash
bash ~/clawd/appleseed-flow/scripts/run-experiment.sh {{EXPERIMENT_NAME}} --max-rounds 3 --baseline 0.92
```

Monitor with: tail -f experiments/sopbench-bank/{{EXPERIMENT_NAME}}/logs/full-run.log

## On REJECT: Analyze, fix, retry (up to 2 retries)
If the gate verdict is REJECT:
1. Analyze WHY — read the failure distribution, identify the mechanism
2. Write analysis in thoughts.md
3. Fix the code
4. Save new diff: git diff > experiments/sopbench-bank/{{EXPERIMENT_NAME}}/code/retry_N.diff
5. Re-run: bash ~/clawd/appleseed-flow/scripts/run-experiment.sh {{EXPERIMENT_NAME}}
   (Note: preflight will fail if dir exists — remove it first or rename)
6. If still REJECT after 2 retries, accept the REJECT and write final report

## After run-experiment.sh finishes: Refine results (CRITICAL)
The wrapper auto-generates skeleton files. You MUST refine them:
1. Update results/summary.json with ACTUAL scores from the log:
   {
     "experiment": "{{EXPERIMENT_NAME}}",
     "score": <float>,
     "passed": <int>,
     "failed": <int>,
     "total": <int>,
     "completion_rate": <float>,
     "smoke": {"score": <float>, "tasks": 5},
     "poc": {"score": <float>, "tasks": 20},
     "full": {"score": <float or null>, "tasks": 134},
     "cost_usd": <float>,
     "elapsed_seconds": <float>,
     "failure_distribution": {...},
     "gate_verdict": "ACCEPT|REJECT",
     "primary_delta": <float vs baseline>
   }
2. Compress large logs: gzip experiments/sopbench-bank/{{EXPERIMENT_NAME}}/logs/full-run.log
3. Write the full report in report.md (must contain: Verdict, Reason, Next sections)
4. Update thoughts.md with observations

## MANDATORY: Update status files
1. Update experiments/sopbench-bank/CURRENT_STATUS.md — add this experiment to the results table
2. Update experiments/sopbench-bank/RESULTS.md — add row to the R7 series table

## MANDATORY: Re-run postflight if it failed
If run-experiment.sh reported postflight failures, fix the artifacts and re-run:
  bash ~/clawd/appleseed-flow/scripts/postflight.sh {{EXPERIMENT_NAME}}
Do NOT finish without a clean postflight.

## MANDATORY: Save to Appleseed Memory
Save experiment results to Appleseed Memory:
  curl -s 'http://127.0.0.1:6420/memories' -X POST -H 'Content-Type: application/json' \
    -d '{"content":"Experiment {{EXPERIMENT_NAME}}: [SCORE]% ([PASSED]/[TOTAL]). Hypothesis: {{HYPOTHESIS_DESCRIPTION}}. Verdict: [VERDICT]. Key finding: [ONE_SENTENCE].","title":"SOPBench {{EXPERIMENT_NAME}} result","labels":["sopbench","autoresearch","experiment"]}'

## Summary of what you MUST do (checklist)
- [ ] Read methodology + status + results
- [ ] Fill design.md with hypothesis
- [ ] Make code changes + git commit
- [ ] Run: bash ~/clawd/appleseed-flow/scripts/run-experiment.sh {{EXPERIMENT_NAME}}
- [ ] On REJECT: analyze + fix + retry (up to 2x)
- [ ] Refine summary.json with actual values
- [ ] Compress logs
- [ ] Write report.md (Verdict, Reason, Next)
- [ ] Update CURRENT_STATUS.md (global)
- [ ] Update RESULTS.md (global)
- [ ] Fix postflight failures if any
- [ ] Git commit all results
- [ ] Save to Appleseed Memory
```

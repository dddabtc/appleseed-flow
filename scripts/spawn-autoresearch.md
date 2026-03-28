# Autoresearch Experiment Spawn Template

Copy this entire block as the `task` parameter for `sessions_spawn`.
Replace `{{EXPERIMENT_NAME}}` with the actual name (e.g. R7v9).
Replace `{{HYPOTHESIS_DESCRIPTION}}` with what you're testing.

---

```
Run autoresearch experiment {{EXPERIMENT_NAME}} for SOPBench bank domain.

## MANDATORY: Read methodology first
1. Read ~/clawd/atlas-flow/DESIGN_AUTORESEARCH_SOPBENCH.md — understand the full architecture
2. Read ~/clawd/atlas-flow/experiments/sopbench-bank/CURRENT_STATUS.md — know where we are
3. Read ~/clawd/atlas-flow/experiments/sopbench-bank/RESULTS.md — know all prior results

## MANDATORY: Run preflight
Run: bash ~/clawd/atlas-flow/scripts/preflight.sh {{EXPERIMENT_NAME}}
If it exits non-zero, STOP and report the error. Do not proceed without a clean preflight.

## Fill in design.md
Write the experiment design in experiments/sopbench-bank/{{EXPERIMENT_NAME}}/design.md:
- Problem: what specific issue are we fixing?
- Hypothesis: {{HYPOTHESIS_DESCRIPTION}}
- Approach: what code changes?
- Expected outcome: predicted score and delta

## Save code diff BEFORE running
After making code changes, save the diff:
  cd ~/clawd/atlas-flow && git diff > experiments/sopbench-bank/{{EXPERIMENT_NAME}}/code/changes.diff
If the diff is empty, something is wrong. Do not proceed with an empty diff.

## Run autoresearch (telescope: smoke → POC → full)
1. Run smoke first (5 tasks). If score = 0, STOP → REJECT immediately.
2. If smoke passes, run POC (20 tasks). If POC < baseline - 5pp, STOP → REJECT.
3. If POC passes gate, run full (134 tasks).

Use the run.sh in experiments/sopbench-bank/{{EXPERIMENT_NAME}}/scripts/run.sh
Monitor with: tail -f experiments/sopbench-bank/{{EXPERIMENT_NAME}}/logs/full-run.log

## On REJECT: Analyze, fix, retry (up to 2 retries)
If the gate verdict is REJECT:
1. Analyze WHY — read the failure distribution, identify the mechanism
2. Write analysis in thoughts.md
3. Fix the code
4. Save new diff: git diff > experiments/sopbench-bank/{{EXPERIMENT_NAME}}/code/retry_N.diff
5. Re-run (max 2 retries total, 3 runs max)
6. If still REJECT after 2 retries, accept the REJECT and write final report

## Collect results
After the run completes:
1. Create results/summary.json with this structure:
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
1. Update experiments/sopbench-bank/{{EXPERIMENT_NAME}}/current_status.md — set to COMPLETED/ACCEPTED/REJECTED
2. Update experiments/sopbench-bank/CURRENT_STATUS.md — add this experiment to the results table
3. Update experiments/sopbench-bank/RESULTS.md — add row to the R7 series table

## MANDATORY: Run postflight
Run: bash ~/clawd/atlas-flow/scripts/postflight.sh {{EXPERIMENT_NAME}}
If it exits non-zero, FIX every failing check and re-run until it passes.
Do NOT finish without a clean postflight.

## MANDATORY: Save to Atlas Memory
Save experiment results to Atlas Memory:
  curl -s 'http://127.0.0.1:6420/memories' -X POST -H 'Content-Type: application/json' \
    -d '{"content":"Experiment {{EXPERIMENT_NAME}}: [SCORE]% ([PASSED]/[TOTAL]). Hypothesis: {{HYPOTHESIS_DESCRIPTION}}. Verdict: [VERDICT]. Key finding: [ONE_SENTENCE].","title":"SOPBench {{EXPERIMENT_NAME}} result","labels":["sopbench","autoresearch","experiment"]}'

## Summary of what you MUST do (checklist)
- [ ] Read methodology + status + results
- [ ] Run preflight.sh
- [ ] Fill design.md
- [ ] Save code diff
- [ ] Run experiment (smoke → POC → full)
- [ ] On REJECT: analyze + fix + retry (up to 2x)
- [ ] Create summary.json
- [ ] Compress logs
- [ ] Write report.md (Verdict, Reason, Next)
- [ ] Update current_status.md (experiment)
- [ ] Update CURRENT_STATUS.md (global)
- [ ] Update RESULTS.md (global)
- [ ] Run postflight.sh (must pass)
- [ ] Save to Atlas Memory
```

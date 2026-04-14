#!/usr/bin/env bash
# preflight.sh — Create experiment directory structure per methodology.
# Usage: preflight.sh <experiment_name>
# Example: preflight.sh R7v9
#
# EXIT 0 = all created successfully
# EXIT 1 = something failed
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# ── Validate args ──────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo -e "${RED}ERROR: Missing experiment name.${NC}"
    echo "Usage: $0 <experiment_name>"
    echo "Example: $0 R7v9"
    exit 1
fi

EXPERIMENT_NAME="$1"

# ── Resolve paths ──────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BANK_DIR="$REPO_ROOT/experiments/sopbench-bank"
EXP_DIR="$BANK_DIR/$EXPERIMENT_NAME"

# ── Guard: don't overwrite existing experiment ─────────────────
if [[ -d "$EXP_DIR" ]]; then
    echo -e "${RED}ERROR: Experiment directory already exists: $EXP_DIR${NC}"
    echo "If you want to start fresh, remove it first: rm -rf $EXP_DIR"
    exit 1
fi

echo "═══════════════════════════════════════════════════════"
echo " PREFLIGHT: Creating experiment $EXPERIMENT_NAME"
echo "═══════════════════════════════════════════════════════"

CREATED=()
FAILED=()

# Helper: create dir and track result
mk() {
    local dir="$1"
    if mkdir -p "$dir"; then
        CREATED+=("$dir")
    else
        FAILED+=("$dir")
    fi
}

# Helper: write file and track result
wf() {
    local file="$1"
    local content="$2"
    if echo "$content" > "$file"; then
        CREATED+=("$file")
    else
        FAILED+=("$file")
    fi
}

# ── Create directory structure ─────────────────────────────────
mk "$EXP_DIR"
mk "$EXP_DIR/scripts"
mk "$EXP_DIR/code"
mk "$EXP_DIR/logs"
mk "$EXP_DIR/results"

# ── Create template files ─────────────────────────────────────

wf "$EXP_DIR/design.md" "# $EXPERIMENT_NAME Design

## Problem
<!-- What specific problem does this experiment address? -->

## Hypothesis
<!-- What do you expect to happen and why? Be specific. -->

## Approach
<!-- What code changes / config changes will you make? -->

## Expected Outcome
<!-- Quantitative prediction: expected score, expected delta from baseline -->

## Files Changed
<!-- List every file modified, with one-line description -->
"

wf "$EXP_DIR/plan.md" "# $EXPERIMENT_NAME Plan

## Steps
1. <!-- Step 1 -->
2. <!-- Step 2 -->
3. <!-- Step 3 -->

## Evaluation
- Smoke: 5 tasks
- POC: 20 tasks
- Full: 134 tasks (only if POC passes gate)

## Rollback
<!-- How to revert if this fails -->
"

wf "$EXP_DIR/thoughts.md" "# $EXPERIMENT_NAME Thoughts

## Initial Observations
<!-- What do you notice before starting? -->

## During Experiment
<!-- Log observations as you go -->

## Post-Experiment
<!-- What did you learn? -->
"

wf "$EXP_DIR/report.md" "# $EXPERIMENT_NAME Report

## Summary
<!-- One-paragraph summary of what happened -->

## Results
| Phase | Score | Tasks | Gate |
|-------|-------|-------|------|
| Smoke | | 5 | |
| POC | | 20 | |
| Full | | 134 | |

## Verdict
<!-- ACCEPT / REJECT / EXPLORE -->

## Reason
<!-- Why this verdict? Reference data. -->

## Failure Analysis
<!-- Breakdown of failure types -->

## Next
<!-- What should the next experiment investigate? -->
"

wf "$EXP_DIR/current_status.md" "# $EXPERIMENT_NAME Status: RUNNING

- **Phase**: Preflight complete, awaiting experiment execution
- **Score**: —
- **Gate**: —
- **Date**: $(date -u +%Y-%m-%dT%H:%M:%SZ)
"

# ── Create run.sh template ─────────────────────────────────────
wf "$EXP_DIR/scripts/run.sh" '#!/bin/bash
cd /home/ubuntu/clawd/appleseed-flow
PYTHONPATH=/home/ubuntu/clawd/appleseed-flow nohup python3 -m engine.autoresearch.run_autoresearch \
  --baseline 0.91 \
  --model gpt-5.4 \
  --api-base https://www.right.codes/codex/v1 \
  --api-key sk-5a01fc31c79e437c848992bf76951ad0 \
  --tasks-path data/bank_tasks.json \
  --benchmark-name sopbench-bank \
  --max-rounds 1 \
  --threshold 0.02 \
  --max-steps 18 \
  --project-dir /home/ubuntu/clawd/appleseed-flow \
  --fresh \
  > experiments/sopbench-bank/'"$EXPERIMENT_NAME"'/logs/full-run.log 2>&1 &
echo "PID: $!"
'
chmod +x "$EXP_DIR/scripts/run.sh"

# ── Print checklist ────────────────────────────────────────────
echo ""
echo -e "${GREEN}✓ Created:${NC}"
for item in "${CREATED[@]}"; do
    echo "  ✓ $(echo "$item" | sed "s|$REPO_ROOT/||")"
done

if [[ ${#FAILED[@]} -gt 0 ]]; then
    echo ""
    echo -e "${RED}✗ Failed:${NC}"
    for item in "${FAILED[@]}"; do
        echo "  ✗ $(echo "$item" | sed "s|$REPO_ROOT/||")"
    done
    echo ""
    echo -e "${RED}PREFLIGHT FAILED — ${#FAILED[@]} item(s) could not be created.${NC}"
    exit 1
fi

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN} PREFLIGHT COMPLETE${NC}"
echo "═══════════════════════════════════════════════════════"
echo ""
echo "Directory: $EXP_DIR"
echo ""
echo "Next steps:"
echo "  1. Fill in design.md with your hypothesis"
echo "  2. Make code changes and save diff to code/"
echo "  3. Run: $EXP_DIR/scripts/run.sh"
echo "  4. After completion: postflight.sh $EXPERIMENT_NAME"
exit 0

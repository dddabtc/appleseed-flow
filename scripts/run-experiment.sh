#!/usr/bin/env bash
# run-experiment.sh — Single entry point for the entire experiment lifecycle.
# Forces preflight and postflight to run. No way to skip them.
#
# Usage: run-experiment.sh <experiment_name> [autoresearch_args...]
#
# Examples:
#   run-experiment.sh R7v10
#   run-experiment.sh R7v10 --max-rounds 3 --baseline 0.92
#
# EXIT 0 = experiment completed (check verdict for ACCEPT/REJECT)
# EXIT 1 = preflight failed or fatal error (experiment never ran)
set -uo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# ── Validate args ──────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo -e "${RED}ERROR: Missing experiment name.${NC}"
    echo "Usage: $0 <experiment_name> [autoresearch_args...]"
    echo "Example: $0 R7v10 --max-rounds 3"
    exit 1
fi

EXPERIMENT_NAME="$1"
shift
EXTRA_ARGS=("$@")

# ── Resolve paths ──────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BANK_DIR="$REPO_ROOT/experiments/sopbench-bank"
EXP_DIR="$BANK_DIR/$EXPERIMENT_NAME"
LOG_FILE="$EXP_DIR/logs/full-run.log"

# ── Defaults (can be overridden via extra args) ────────────────
DEFAULT_BASELINE="0.91"
DEFAULT_MODEL="gpt-5.4"
DEFAULT_API_BASE="${RIGHTCODES_API_BASE:-https://www.right.codes/codex/v1}"
DEFAULT_API_KEY="${RIGHTCODES_API_KEY:-}"
DEFAULT_FALLBACK_API_BASE="${APIPORT_API_BASE:-https://apiport.cc.cd/v1}"
DEFAULT_FALLBACK_API_KEY="${APIPORT_API_KEY:-}"
DEFAULT_TASKS_PATH="data/bank_tasks.json"
DEFAULT_BENCHMARK="sopbench-bank"
DEFAULT_MAX_ROUNDS="1"
DEFAULT_THRESHOLD="0.02"
DEFAULT_MAX_STEPS="18"

STARTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
STARTED_EPOCH=$(date +%s)

echo ""
echo -e "${BOLD}╔═══════════════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}║  run-experiment.sh — Experiment Lifecycle Wrapper     ║${NC}"
echo -e "${BOLD}╚═══════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  Experiment:  ${CYAN}$EXPERIMENT_NAME${NC}"
echo -e "  Started:     $STARTED_AT"
echo -e "  Extra args:  ${EXTRA_ARGS[*]:-none}"
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 1: PREFLIGHT (mandatory — abort on failure)
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[1/7] PREFLIGHT${NC}"
echo "────────────────────────────────────────────────────────"

bash "$SCRIPT_DIR/preflight.sh" "$EXPERIMENT_NAME"
PREFLIGHT_EXIT=$?

if [[ $PREFLIGHT_EXIT -ne 0 ]]; then
    echo ""
    echo -e "${RED}ABORT: Preflight failed (exit $PREFLIGHT_EXIT). Experiment will NOT run.${NC}"
    exit 1
fi

echo -e "${GREEN}Preflight passed.${NC}"
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 2: CHECK HYPOTHESIS IN design.md
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[2/7] HYPOTHESIS CHECK${NC}"
echo "────────────────────────────────────────────────────────"

DESIGN_FILE="$EXP_DIR/design.md"
if [[ -f "$DESIGN_FILE" ]]; then
    # Check if hypothesis section still has only the template placeholder
    HYPOTHESIS_CONTENT=$(sed -n '/^## Hypothesis/,/^## /p' "$DESIGN_FILE" | grep -v '^##' | grep -v '^\s*$' | grep -v '<!--')
    if [[ -z "$HYPOTHESIS_CONTENT" ]]; then
        echo -e "${YELLOW}WARNING: design.md hypothesis section is empty (still template).${NC}"
        echo -e "${YELLOW}Fill in $DESIGN_FILE before the experiment produces meaningful results.${NC}"
        echo ""
        echo -e "  Edit: $DESIGN_FILE"
        echo ""
        # Non-interactive: print warning but continue (agent fills this in)
        echo -e "${YELLOW}Continuing anyway — agent is expected to fill this in.${NC}"
    else
        echo -e "${GREEN}Hypothesis found in design.md.${NC}"
    fi
else
    echo -e "${YELLOW}WARNING: design.md not found at $DESIGN_FILE${NC}"
fi
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 3: SAVE GIT DIFF
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[3/7] SAVING GIT DIFF${NC}"
echo "────────────────────────────────────────────────────────"

cd "$REPO_ROOT"
DIFF_FILE="$EXP_DIR/code/changes.diff"

git diff > "$DIFF_FILE" 2>/dev/null || true

if [[ -s "$DIFF_FILE" ]]; then
    DIFF_LINES=$(wc -l < "$DIFF_FILE")
    echo -e "${GREEN}Saved git diff ($DIFF_LINES lines) → code/changes.diff${NC}"
else
    # Also try staged changes
    git diff --cached > "$DIFF_FILE" 2>/dev/null || true
    if [[ -s "$DIFF_FILE" ]]; then
        DIFF_LINES=$(wc -l < "$DIFF_FILE")
        echo -e "${GREEN}Saved staged diff ($DIFF_LINES lines) → code/changes.diff${NC}"
    else
        echo -e "${YELLOW}WARNING: No git diff found (working tree clean). This may be fine if changes were already committed.${NC}"
        # Write a note so postflight doesn't fail on empty file
        echo "# No uncommitted changes at experiment start ($STARTED_AT)" > "$DIFF_FILE"
        echo "# Changes may have been committed before running." >> "$DIFF_FILE"
    fi
fi
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 4: RUN AUTORESEARCH
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[4/7] RUNNING AUTORESEARCH${NC}"
echo "────────────────────────────────────────────────────────"

cd "$REPO_ROOT"

# Build the autoresearch command
# Start with defaults, then allow EXTRA_ARGS to override
AUTORESEARCH_CMD=(
    python3 -m engine.autoresearch.run_autoresearch
    --baseline "$DEFAULT_BASELINE"
    --model "$DEFAULT_MODEL"
    --api-base "$DEFAULT_API_BASE"
    --tasks-path "$DEFAULT_TASKS_PATH"
    --benchmark-name "$DEFAULT_BENCHMARK"
    --max-rounds "$DEFAULT_MAX_ROUNDS"
    --threshold "$DEFAULT_THRESHOLD"
    --max-steps "$DEFAULT_MAX_STEPS"
    --project-dir "$REPO_ROOT"
    --fresh
)

if [[ -n "$DEFAULT_API_KEY" ]]; then
    AUTORESEARCH_CMD+=(--api-key "$DEFAULT_API_KEY")
fi

if [[ -n "$DEFAULT_FALLBACK_API_BASE" ]]; then
    AUTORESEARCH_CMD+=(--fallback-api-base "$DEFAULT_FALLBACK_API_BASE")
    if [[ -n "$DEFAULT_FALLBACK_API_KEY" ]]; then
        AUTORESEARCH_CMD+=(--fallback-api-key "$DEFAULT_FALLBACK_API_KEY")
    fi
fi

# Append any extra args (these can override defaults if autoresearch supports last-wins)
if [[ ${#EXTRA_ARGS[@]} -gt 0 ]]; then
    AUTORESEARCH_CMD+=("${EXTRA_ARGS[@]}")
fi

echo "Command:"
echo "  PYTHONPATH=$REPO_ROOT ${AUTORESEARCH_CMD[*]}"
echo ""
echo "Log: $LOG_FILE"
echo ""

# Run in foreground so we capture the exit code
PYTHONPATH="$REPO_ROOT" "${AUTORESEARCH_CMD[@]}" > "$LOG_FILE" 2>&1
AUTORESEARCH_EXIT=$?

ENDED_EPOCH=$(date +%s)
ELAPSED=$((ENDED_EPOCH - STARTED_EPOCH))

echo ""
if [[ $AUTORESEARCH_EXIT -eq 0 ]]; then
    echo -e "${GREEN}Autoresearch finished (exit 0) in ${ELAPSED}s.${NC}"
else
    echo -e "${YELLOW}Autoresearch finished with exit code $AUTORESEARCH_EXIT in ${ELAPSED}s.${NC}"
fi

# Check for REJECT in output
REJECT_DETECTED=false
if grep -qi "REJECT" "$LOG_FILE" 2>/dev/null; then
    REJECT_DETECTED=true
    echo ""
    echo -e "${YELLOW}╔═══════════════════════════════════════════════════════╗${NC}"
    echo -e "${YELLOW}║  REJECT detected in autoresearch output.             ║${NC}"
    echo -e "${YELLOW}║  The agent should analyze failures and decide on     ║${NC}"
    echo -e "${YELLOW}║  retry. This wrapper does NOT auto-retry.            ║${NC}"
    echo -e "${YELLOW}╚═══════════════════════════════════════════════════════╝${NC}"
fi
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 5: COLLECT RESULTS
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[5/7] COLLECTING RESULTS${NC}"
echo "────────────────────────────────────────────────────────"

# 5a. Copy autoresearch logs to experiment logs dir
# Autoresearch may write logs to various places; copy what we can find
AUTORESEARCH_LOG_DIR="$REPO_ROOT/logs"
if [[ -d "$AUTORESEARCH_LOG_DIR" ]]; then
    COPIED=0
    for f in "$AUTORESEARCH_LOG_DIR"/*.log "$AUTORESEARCH_LOG_DIR"/*.json; do
        if [[ -f "$f" ]]; then
            cp "$f" "$EXP_DIR/logs/" 2>/dev/null && ((COPIED++)) || true
        fi
    done
    echo "Copied $COPIED file(s) from autoresearch logs dir."
fi

# Also check for round_result.json in common locations
for candidate in \
    "$REPO_ROOT/round_result.json" \
    "$REPO_ROOT/results/round_result.json" \
    "$REPO_ROOT/output/round_result.json"; do
    if [[ -f "$candidate" ]]; then
        cp "$candidate" "$EXP_DIR/results/" 2>/dev/null || true
        echo "Copied $(basename "$candidate") → results/"
    fi
done

# 5b. Generate results/summary.json from autoresearch output
SUMMARY_FILE="$EXP_DIR/results/summary.json"

# Try to extract score from log file
SCORE=""
PASSED=""
FAILED=""
TOTAL=""
GATE_VERDICT="UNKNOWN"

if [[ -f "$LOG_FILE" ]]; then
    # Try common patterns in autoresearch output
    SCORE=$(grep -oP 'accuracy["\s:=]+\K[0-9.]+' "$LOG_FILE" 2>/dev/null | tail -1 || true)
    PASSED=$(grep -oP 'passed["\s:=]+\K[0-9]+' "$LOG_FILE" 2>/dev/null | tail -1 || true)
    FAILED=$(grep -oP 'failed["\s:=]+\K[0-9]+' "$LOG_FILE" 2>/dev/null | tail -1 || true)
    TOTAL=$(grep -oP 'total["\s:=]+\K[0-9]+' "$LOG_FILE" 2>/dev/null | tail -1 || true)

    if [[ "$REJECT_DETECTED" == "true" ]]; then
        GATE_VERDICT="REJECT"
    elif grep -qi "ACCEPT" "$LOG_FILE" 2>/dev/null; then
        GATE_VERDICT="ACCEPT"
    fi
fi

cat > "$SUMMARY_FILE" <<EOF
{
  "experiment": "$EXPERIMENT_NAME",
  "score": ${SCORE:-null},
  "passed": ${PASSED:-null},
  "failed": ${FAILED:-null},
  "total": ${TOTAL:-null},
  "completion_rate": null,
  "smoke": {"score": null, "tasks": 5},
  "poc": {"score": null, "tasks": 20},
  "full": {"score": null, "tasks": 134},
  "cost_usd": null,
  "elapsed_seconds": $ELAPSED,
  "gate_verdict": "$GATE_VERDICT",
  "autoresearch_exit_code": $AUTORESEARCH_EXIT,
  "started_at": "$STARTED_AT",
  "ended_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "note": "Auto-generated by run-experiment.sh. Agent should update with actual values."
}
EOF

echo -e "${GREEN}Generated results/summary.json (agent should refine with actual values).${NC}"
echo ""

# 5c. Update current_status.md
STATUS_FILE="$EXP_DIR/current_status.md"
if [[ "$GATE_VERDICT" == "REJECT" ]]; then
    STATUS_LABEL="REJECTED"
elif [[ "$GATE_VERDICT" == "ACCEPT" ]]; then
    STATUS_LABEL="ACCEPTED"
elif [[ $AUTORESEARCH_EXIT -ne 0 ]]; then
    STATUS_LABEL="FAILED (exit $AUTORESEARCH_EXIT)"
else
    STATUS_LABEL="COMPLETED"
fi

cat > "$STATUS_FILE" <<EOF
# $EXPERIMENT_NAME Status: $STATUS_LABEL

- **Phase**: Autoresearch finished
- **Score**: ${SCORE:-pending agent update}
- **Gate**: $GATE_VERDICT
- **Exit Code**: $AUTORESEARCH_EXIT
- **Elapsed**: ${ELAPSED}s
- **Started**: $STARTED_AT
- **Ended**: $(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF

echo -e "${GREEN}Updated current_status.md → $STATUS_LABEL${NC}"
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 6: POSTFLIGHT (report pass/fail, don't block)
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[6/7] POSTFLIGHT${NC}"
echo "────────────────────────────────────────────────────────"

bash "$SCRIPT_DIR/postflight.sh" "$EXPERIMENT_NAME"
POSTFLIGHT_EXIT=$?

if [[ $POSTFLIGHT_EXIT -ne 0 ]]; then
    echo ""
    echo -e "${YELLOW}Postflight reported failures (exit $POSTFLIGHT_EXIT).${NC}"
    echo -e "${YELLOW}Experiment already ran — fix artifacts and re-run postflight manually.${NC}"
else
    echo -e "${GREEN}Postflight passed.${NC}"
fi
echo ""

# ══════════════════════════════════════════════════════════════
# STEP 7: FINAL SUMMARY
# ══════════════════════════════════════════════════════════════
echo -e "${BOLD}[7/7] SUMMARY${NC}"
echo "════════════════════════════════════════════════════════"
echo ""
echo -e "  Experiment:     ${CYAN}$EXPERIMENT_NAME${NC}"
echo -e "  Autoresearch:   exit $AUTORESEARCH_EXIT"
echo -e "  Gate Verdict:   $GATE_VERDICT"
echo -e "  Score:          ${SCORE:-N/A}"
echo -e "  Elapsed:        ${ELAPSED}s"
echo -e "  Preflight:      ${GREEN}PASS${NC}"
if [[ $POSTFLIGHT_EXIT -eq 0 ]]; then
    echo -e "  Postflight:     ${GREEN}PASS${NC}"
else
    echo -e "  Postflight:     ${YELLOW}FAIL (non-blocking)${NC}"
fi
echo ""
echo -e "  Log:            $LOG_FILE"
echo -e "  Summary JSON:   $SUMMARY_FILE"
echo -e "  Experiment dir: $EXP_DIR"
echo ""

if [[ "$REJECT_DETECTED" == "true" ]]; then
    echo -e "${YELLOW}REJECT detected. Agent should analyze failures and decide on retry.${NC}"
    echo -e "${YELLOW}Do NOT auto-retry from this wrapper.${NC}"
fi

echo ""
echo "════════════════════════════════════════════════════════"
echo -e "${GREEN}run-experiment.sh complete.${NC}"
echo "════════════════════════════════════════════════════════"

exit $AUTORESEARCH_EXIT

#!/usr/bin/env bash
# postflight.sh — Validate experiment artifacts after completion.
# Usage: postflight.sh <experiment_name>
# Example: postflight.sh R7v7
#
# EXIT 0 = all checks pass, auto-commits
# EXIT 1 = one or more checks failed
set -uo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# ── Validate args ──────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo -e "${RED}ERROR: Missing experiment name.${NC}"
    echo "Usage: $0 <experiment_name>"
    echo "Example: $0 R7v7"
    exit 1
fi

EXPERIMENT_NAME="$1"

# ── Resolve paths ──────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BANK_DIR="$REPO_ROOT/experiments/sopbench-bank"
EXP_DIR="$BANK_DIR/$EXPERIMENT_NAME"

# ── Guard: experiment must exist ───────────────────────────────
if [[ ! -d "$EXP_DIR" ]]; then
    echo -e "${RED}ERROR: Experiment directory does not exist: $EXP_DIR${NC}"
    echo "Did you run preflight.sh first?"
    exit 1
fi

echo "═══════════════════════════════════════════════════════"
echo " POSTFLIGHT: Validating experiment $EXPERIMENT_NAME"
echo "═══════════════════════════════════════════════════════"
echo ""

PASS_COUNT=0
FAIL_COUNT=0
WARN_COUNT=0

# Helper: check and report
check() {
    local label="$1"
    local result="$2"  # "pass", "fail", "warn"
    local detail="$3"

    case "$result" in
        pass)
            echo -e "  ${GREEN}PASS${NC}  $label"
            ((PASS_COUNT++))
            ;;
        fail)
            echo -e "  ${RED}FAIL${NC}  $label"
            [[ -n "$detail" ]] && echo -e "        ${RED}→ $detail${NC}"
            ((FAIL_COUNT++))
            ;;
        warn)
            echo -e "  ${YELLOW}WARN${NC}  $label"
            [[ -n "$detail" ]] && echo -e "        ${YELLOW}→ $detail${NC}"
            ((WARN_COUNT++))
            ;;
    esac
}

# Helper: check file exists and is non-empty
check_file() {
    local file="$1"
    local label="$2"
    if [[ ! -f "$file" ]]; then
        check "$label" "fail" "File missing: $file"
        return 1
    elif [[ ! -s "$file" ]]; then
        check "$label" "fail" "File exists but is empty: $file"
        return 1
    else
        check "$label" "pass" ""
        return 0
    fi
}

# Helper: check directory exists
check_dir() {
    local dir="$1"
    local label="$2"
    if [[ ! -d "$dir" ]]; then
        check "$label" "fail" "Directory missing: $dir"
        return 1
    else
        check "$label" "pass" ""
        return 0
    fi
}

# ── 1. Required directories ───────────────────────────────────
echo "Directories:"
check_dir "$EXP_DIR/scripts" "scripts/"
check_dir "$EXP_DIR/code" "code/"
check_dir "$EXP_DIR/logs" "logs/"
check_dir "$EXP_DIR/results" "results/"
echo ""

# ── 2. Required files ─────────────────────────────────────────
echo "Required files:"
check_file "$EXP_DIR/design.md" "design.md"
check_file "$EXP_DIR/plan.md" "plan.md"
check_file "$EXP_DIR/thoughts.md" "thoughts.md"
check_file "$EXP_DIR/report.md" "report.md"
check_file "$EXP_DIR/current_status.md" "current_status.md"
echo ""

# ── 3. Code artifacts ─────────────────────────────────────────
echo "Code artifacts (code/ must have ≥1 .diff or .patch):"
DIFF_COUNT=$(find "$EXP_DIR/code" -maxdepth 1 \( -name "*.diff" -o -name "*.patch" \) 2>/dev/null | wc -l)
if [[ "$DIFF_COUNT" -gt 0 ]]; then
    check "code/ has $DIFF_COUNT diff/patch file(s)" "pass" ""
else
    check "code/ has no .diff or .patch files" "fail" "Save your code changes: git diff > $EXP_DIR/code/changes.diff"
fi
echo ""

# ── 4. Log artifacts ──────────────────────────────────────────
echo "Log artifacts (logs/ must have ≥1 .log or .log.gz):"
LOG_COUNT=$(find "$EXP_DIR/logs" -maxdepth 1 \( -name "*.log" -o -name "*.log.gz" \) 2>/dev/null | wc -l)
if [[ "$LOG_COUNT" -gt 0 ]]; then
    check "logs/ has $LOG_COUNT log file(s)" "pass" ""
else
    check "logs/ has no log files" "fail" "Run the experiment first — logs should be written to logs/"
fi

# Check for uncompressed large logs (warn, not fail)
LARGE_LOGS=$(find "$EXP_DIR/logs" -maxdepth 1 -name "*.log" -size +10M 2>/dev/null)
if [[ -n "$LARGE_LOGS" ]]; then
    while IFS= read -r logfile; do
        SIZE=$(du -h "$logfile" | cut -f1)
        check "Uncompressed log >10MB: $(basename "$logfile") ($SIZE)" "warn" "Consider: gzip $logfile"
    done <<< "$LARGE_LOGS"
fi
echo ""

# ── 5. Results artifacts ──────────────────────────────────────
echo "Results artifacts (results/ must have summary.json or round_result.json):"
RESULTS_JSON=""
if [[ -f "$EXP_DIR/results/summary.json" ]]; then
    RESULTS_JSON="$EXP_DIR/results/summary.json"
elif [[ -f "$EXP_DIR/results/round_result.json" ]]; then
    RESULTS_JSON="$EXP_DIR/results/round_result.json"
fi

if [[ -n "$RESULTS_JSON" ]]; then
    RESULTS_BASENAME=$(basename "$RESULTS_JSON")
    if python3 -c "import json; json.load(open('$RESULTS_JSON'))" 2>/dev/null; then
        check "results/$RESULTS_BASENAME exists and is valid JSON" "pass" ""
    else
        check "results/$RESULTS_BASENAME exists but is invalid JSON" "fail" "Fix the JSON syntax"
    fi
else
    check "results/ has no summary.json or round_result.json" "fail" "Create summary.json with experiment results"
fi
echo ""

# ── 6. Report quality ─────────────────────────────────────────
echo "Report quality:"
if [[ -f "$EXP_DIR/report.md" ]]; then
    REPORT_CONTENT=$(cat "$EXP_DIR/report.md")
    REPORT_LINES=$(echo "$REPORT_CONTENT" | wc -l)
    
    # Check it's not just the template (template has <!-- comments --> and no real content)
    REAL_LINES=$(echo "$REPORT_CONTENT" | grep -v '^\s*$' | grep -v '^\s*#' | grep -v '<!--' | grep -v -F -- '-->' | grep -v '^|' | grep -v '^-' | wc -l)
    if [[ "$REAL_LINES" -lt 3 ]]; then
        check "report.md has real content" "fail" "Report appears to be just the template ($REAL_LINES content lines). Write actual findings."
    else
        check "report.md has real content ($REAL_LINES content lines)" "pass" ""
    fi

    # Check for required sections (accept common synonyms)
    # Verdict: also accept "Summary", "Conclusion", "Gate", "Result"
    if echo "$REPORT_CONTENT" | grep -qiE "(verdict|summary|conclusion|gate|result)"; then
        check "report.md has verdict/summary section" "pass" ""
    else
        check "report.md missing verdict/summary section" "fail" "Add a Verdict or Summary section to report.md"
    fi

    # Reason: also accept "Analysis", "Reason", "Finding", "Root Cause", "Failure"
    if echo "$REPORT_CONTENT" | grep -qiE "(reason|analysis|finding|root.cause|failure|observation)"; then
        check "report.md has analysis/reason section" "pass" ""
    else
        check "report.md missing analysis/reason section" "fail" "Add a Reason or Analysis section to report.md"
    fi

    # Next: also accept "Next Steps", "Future", "Follow-up", "TODO"
    if echo "$REPORT_CONTENT" | grep -qiE "(next|future|follow.up|todo)"; then
        check "report.md has next-steps section" "pass" ""
    else
        check "report.md missing next-steps section" "fail" "Add a Next Steps section to report.md"
    fi
else
    check "report.md" "fail" "File missing entirely"
fi
echo ""

# ── 7. Status file ────────────────────────────────────────────
echo "Status check:"
if [[ -f "$EXP_DIR/current_status.md" ]]; then
    STATUS_CONTENT=$(cat "$EXP_DIR/current_status.md")
    if echo "$STATUS_CONTENT" | grep -qi "RUNNING"; then
        check "current_status.md still says RUNNING" "warn" "Update status to COMPLETED, ACCEPTED, or REJECTED"
    elif echo "$STATUS_CONTENT" | grep -qiE "(COMPLETED|ACCEPTED|REJECTED)"; then
        check "current_status.md has final status" "pass" ""
    else
        check "current_status.md status unclear" "warn" "Should contain COMPLETED, ACCEPTED, or REJECTED"
    fi
fi
echo ""

# ── Summary ────────────────────────────────────────────────────
echo "═══════════════════════════════════════════════════════"
echo " POSTFLIGHT SUMMARY: $EXPERIMENT_NAME"
echo "═══════════════════════════════════════════════════════"
echo ""
echo -e "  ${GREEN}PASS${NC}: $PASS_COUNT"
echo -e "  ${RED}FAIL${NC}: $FAIL_COUNT"
echo -e "  ${YELLOW}WARN${NC}: $WARN_COUNT"
echo ""

if [[ "$FAIL_COUNT" -gt 0 ]]; then
    echo -e "${RED}POSTFLIGHT FAILED — $FAIL_COUNT check(s) did not pass.${NC}"
    echo "Fix the issues above and re-run: $0 $EXPERIMENT_NAME"
    exit 1
fi

# ── Auto-commit if all checks pass ────────────────────────────
echo -e "${GREEN}All checks passed.${NC}"
echo ""
echo "Auto-committing experiment artifacts..."

cd "$REPO_ROOT"
git add "experiments/sopbench-bank/$EXPERIMENT_NAME/" 2>/dev/null || true

# Check if there's anything to commit
if git diff --cached --quiet 2>/dev/null; then
    echo "Nothing new to commit (already committed or no changes)."
else
    git commit -m "experiment($EXPERIMENT_NAME): postflight validated — all artifacts present" 2>/dev/null
    echo -e "${GREEN}Committed experiment artifacts.${NC}"
fi

echo ""
echo "═══════════════════════════════════════════════════════"
echo -e "${GREEN} POSTFLIGHT COMPLETE${NC}"
echo "═══════════════════════════════════════════════════════"
exit 0

#!/usr/bin/env bash
# run_autoresearch.sh — Automated poc20 + 134 full eval for each round
#
# Usage:
#   ./run_autoresearch.sh poc20           # run poc20 smoke only
#   ./run_autoresearch.sh full134         # run full 134 eval only
#   ./run_autoresearch.sh all ROUND_TAG   # poc20 then full134, save to ROUND_TAG
#   ./run_autoresearch.sh baseline        # run both and save as v4-baseline
#
# Environment variables (optional):
#   LLM_URL     LLM API base URL (default: https://www.right.codes/codex/v1)
#   LLM_MODEL   model name        (default: gpt-5.4)
#   API_KEY     API key           (reads from .env if not set)
#   MAX_STEPS   agent max steps   (default: 15)
#
# Output:
#   experiments/sopbench-bank/results/<ROUND_TAG>-poc20.json
#   experiments/sopbench-bank/results/<ROUND_TAG>-full134.json
#   experiments/sopbench-bank/results/<ROUND_TAG>-poc20.log
#   experiments/sopbench-bank/results/<ROUND_TAG>-full134.log

set -euo pipefail

# ── Config ─────────────────────────────────────────────────────────────────────

APPLESEED_FLOW_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$APPLESEED_FLOW_ROOT"

# Load .env if present (for API_KEY)
if [[ -f ".env" ]]; then
    set -o allexport
    source .env
    set +o allexport
fi

LLM_URL="${LLM_URL:-https://www.right.codes/codex/v1}"
LLM_MODEL="${LLM_MODEL:-gpt-5.4}"
API_KEY="${API_KEY:-sk-5a01fc31c79e437c848992bf76951ad0}"
MAX_STEPS="${MAX_STEPS:-15}"
TASKS_PATH="$APPLESEED_FLOW_ROOT/data/bank_tasks.json"
RESULTS_DIR="$APPLESEED_FLOW_ROOT/experiments/sopbench-bank/results"
LEDGER="$APPLESEED_FLOW_ROOT/experiments/sopbench-bank/autoresearch-project/ledger.jsonl"

# ── Python runner snippet ───────────────────────────────────────────────────────

run_python_eval() {
    local mode="$1"      # poc or full
    local count="$2"     # 20 or None
    local outfile="$3"
    local logfile="$4"

    python3 - <<PYEOF 2>&1 | tee "$logfile"
import json, sys, os, logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

sys.path.insert(0, "$APPLESEED_FLOW_ROOT")

from engine.autoresearch.evaluate_fn import make_evaluate_fn

eval_fn = make_evaluate_fn(
    llm_url="$LLM_URL",
    llm_model="$LLM_MODEL",
    api_key="$API_KEY",
    tasks_path="$TASKS_PATH",
    compile_mode="agent_loop",
    agent_max_steps=$MAX_STEPS,
)

count_val = $count if "$count" != "None" else None
print(f"=== Eval: mode=$mode count={count_val} model=$LLM_MODEL max_steps=$MAX_STEPS ===")
score, details = eval_fn(count=count_val, mode="$mode")

out = {
    "score": score,
    "total": details["total_tasks"],
    "passed": details["passed"],
    "failed": details["failed"],
    "completed": details.get("completed", 0),
    "error_breakdown": details["error_breakdown"],
    "task_results": [],
    "llm_model": "$LLM_MODEL",
    "max_steps": $MAX_STEPS,
    "compile_mode": "agent_loop",
}

for tr in details["task_results"]:
    outcome = tr.get("outcome", {})
    out["task_results"].append({
        "label": tr["label"],
        "task_name": tr["task_name"],
        "variant": tr["variant"],
        "passed": tr["passed"],
        "completed": tr.get("completed", False),
        "failure_reason": tr.get("failure_reason"),
        "no_tool_call_error": outcome.get("no_tool_call_error"),
        "constraint_not_violated": outcome.get("constraint_not_violated"),
        "database_match": outcome.get("database_match"),
        "action_successfully_called": outcome.get("action_successfully_called"),
        "dirgraph_satisfied": outcome.get("dirgraph_satisfied"),
        "action_called_correctly": outcome.get("action_called_correctly"),
        "action_should_succeed": outcome.get("action_should_succeed"),
        "steps_taken": tr.get("steps_taken", 0),
        "elapsed_seconds": tr.get("elapsed_seconds", 0),
    })

with open("$outfile", "w") as f:
    json.dump(out, f, indent=2)

print(f"\\n=== Results: {score:.4f} ({out['passed']}/{out['total']}) ===")
print(f"Error breakdown: {out['error_breakdown']}")
print()
for tr in out["task_results"]:
    status = "PASS" if tr["passed"] else "FAIL"
    failed = [k for k in ["no_tool_call_error","constraint_not_violated","database_match",
              "action_successfully_called","dirgraph_satisfied","action_called_correctly"]
              if tr.get(k) == False]
    print(f"  [{tr['label']:35s}] should_succeed={tr.get('action_should_succeed')}  {status}  {failed if failed else ''}")

print(f"\\nResults saved to: $outfile")
PYEOF
}

# ── Compare with previous best ─────────────────────────────────────────────────

compare_poc20() {
    local outfile="$1"
    local score
    score=$(python3 -c "import json; d=json.load(open('$outfile')); print(d['passed'],'/',d['total'],'=',round(d['score']*100,1),'%')")
    echo "  poc20: $score"
}

compare_full134() {
    local outfile="$1"
    local score
    score=$(python3 -c "import json; d=json.load(open('$outfile')); print(d['passed'],'/',d['total'],'=',round(d['score']*100,1),'%')")
    echo "  full134: $score"
}

# ── Subcommands ────────────────────────────────────────────────────────────────

cmd_poc20() {
    local tag="${1:-manual}"
    local outfile="$RESULTS_DIR/poc20-${tag}.json"
    local logfile="$RESULTS_DIR/poc20-${tag}.log"
    mkdir -p "$RESULTS_DIR"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Running poc20 (tag=$tag) ..."
    source .venv/bin/activate 2>/dev/null || true
    run_python_eval "poc" "20" "$outfile" "$logfile"
    compare_poc20 "$outfile"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] poc20 done → $outfile"
}

cmd_full134() {
    local tag="${1:-manual}"
    local outfile="$RESULTS_DIR/full134-${tag}.json"
    local logfile="$RESULTS_DIR/full134-${tag}.log"
    mkdir -p "$RESULTS_DIR"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Running full134 (tag=$tag) ..."
    source .venv/bin/activate 2>/dev/null || true
    run_python_eval "full" "None" "$outfile" "$logfile"
    compare_full134 "$outfile"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] full134 done → $outfile"
}

cmd_all() {
    local tag="${1:-unnamed}"
    echo "=== Autoresearch Round: $tag ==="
    echo "LLM: $LLM_MODEL @ $LLM_URL  max_steps=$MAX_STEPS"
    echo ""

    # Step 1: poc20 gate
    cmd_poc20 "$tag"
    local poc20_out="$RESULTS_DIR/poc20-${tag}.json"

    # Check poc20 score
    local poc20_passed
    poc20_passed=$(python3 -c "import json; print(json.load(open('$poc20_out'))['passed'])")
    echo ""
    echo "poc20 passed: $poc20_passed / 20"

    # Step 2: prompt before full134
    echo ""
    read -r -p "poc20 result acceptable? Proceed to full134? [y/N] " confirm
    if [[ "$confirm" != "y" && "$confirm" != "Y" ]]; then
        echo "Skipping full134. Revert and analyze poc20 failures."
        exit 1
    fi

    # Step 3: full134
    cmd_full134 "$tag"
    local full134_out="$RESULTS_DIR/full134-${tag}.json"

    echo ""
    echo "=== Round $tag Summary ==="
    compare_poc20 "$poc20_out"
    compare_full134 "$full134_out"
    echo ""
    echo "Next: update ledger.jsonl with result, then commit."
}

cmd_baseline() {
    echo "=== v4 Baseline Run ==="
    cmd_poc20 "v4-baseline"
    cmd_full134 "v4-baseline"
    echo ""
    echo "=== Baseline Summary ==="
    compare_poc20 "$RESULTS_DIR/poc20-v4-baseline.json"
    compare_full134 "$RESULTS_DIR/full134-v4-baseline.json"
}

# ── CI mode (no interactive prompt) ───────────────────────────────────────────

cmd_ci() {
    # Non-interactive: run poc20, if ≥ prev-poc20, run full134
    local tag="${1:-ci}"
    local prev_poc20="${2:-16}"  # previous best poc20 passed count

    echo "=== CI Mode: tag=$tag prev_poc20=$prev_poc20 ==="
    cmd_poc20 "$tag"

    local poc20_out="$RESULTS_DIR/poc20-${tag}.json"
    local poc20_passed
    poc20_passed=$(python3 -c "import json; print(json.load(open('$poc20_out'))['passed'])")

    if [[ "$poc20_passed" -ge "$prev_poc20" ]]; then
        echo "poc20 gate: PASS ($poc20_passed >= $prev_poc20). Running full134..."
        cmd_full134 "$tag"
    else
        echo "poc20 gate: FAIL ($poc20_passed < $prev_poc20). Skipping full134."
        exit 1
    fi
}

# ── Dispatch ───────────────────────────────────────────────────────────────────

case "${1:-help}" in
    poc20)
        cmd_poc20 "${2:-manual}"
        ;;
    full134)
        cmd_full134 "${2:-manual}"
        ;;
    all)
        cmd_all "${2:-unnamed}"
        ;;
    baseline)
        cmd_baseline
        ;;
    ci)
        cmd_ci "${2:-ci}" "${3:-16}"
        ;;
    help|--help|-h)
        echo "Usage: $0 <command> [args]"
        echo ""
        echo "Commands:"
        echo "  poc20 [TAG]              Run poc20 smoke test, save to TAG"
        echo "  full134 [TAG]            Run full 134 eval, save to TAG"
        echo "  all TAG                  Run poc20 + prompt + full134 for a round"
        echo "  baseline                 Run both and save as v4-baseline"
        echo "  ci TAG PREV_POC20_COUNT  Non-interactive: poc20 gate then full134"
        echo ""
        echo "Env vars: LLM_URL, LLM_MODEL, API_KEY, MAX_STEPS"
        ;;
    *)
        echo "Unknown command: $1. Run '$0 help' for usage."
        exit 1
        ;;
esac

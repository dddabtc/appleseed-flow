"""Helpers for creating per-round experiment artifact directories."""

from __future__ import annotations

import gzip
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _capture_git_snapshot(repo_dir: str | Path | None = None) -> dict[str, Any]:
    """Capture the exact git state at this moment for reproducibility.

    Returns commit hash (fixed string), branch, dirty flag, and diff_stat.
    Saved to ``code/git_snapshot.json`` so future readers know exactly which
    code produced the experiment results — no dynamic ``$(git ...)`` needed.
    """
    repo_dir = str(Path(repo_dir).resolve()) if repo_dir else "."
    snapshot: dict[str, Any] = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "repo_dir": repo_dir,
    }

    def _git(*args: str) -> str | None:
        try:
            proc = subprocess.run(
                ["git", "-C", repo_dir, *args],
                capture_output=True, text=True, check=False, timeout=10,
            )
            return proc.stdout.strip() if proc.returncode == 0 else None
        except Exception:
            return None

    snapshot["commit"] = _git("rev-parse", "HEAD") or "unknown"
    snapshot["commit_short"] = _git("rev-parse", "--short", "HEAD") or "unknown"
    snapshot["branch"] = _git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    snapshot["commit_message"] = _git("log", "-1", "--format=%s") or ""

    diff_stat = _git("diff", "--stat", "HEAD")
    snapshot["dirty"] = bool(diff_stat)
    snapshot["diff_stat"] = diff_stat or ""

    return snapshot


def init_experiment_dir(
    benchmark: str,
    round_id: int,
    hypothesis: dict[str, Any] | None,
    config: dict[str, Any] | None,
) -> Path:
    """Create the per-round experiment directory and seed docs.

    Uses config["project_dir"] as the root and never overwrites existing files.
    If a previous run already finalized R{round_id} (round_result.json exists),
    a timestamped suffix is appended to avoid overwriting prior artifacts.
    """
    config = config or {}
    project_dir = Path(config.get("project_dir", ".")).resolve()
    # project_dir is already the intended artifact root when called from experiment-mcp.
    # Do not add another experiments/<benchmark> nesting layer here.
    base_dir = project_dir
    exp_dir = base_dir / f"R{round_id}"

    # If a finalized round_result.json already exists, create a new dir with timestamp
    if (exp_dir / "results" / "round_result.json").exists():
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        exp_dir = base_dir / f"R{round_id}_{ts}"

    exp_dir.mkdir(parents=True, exist_ok=True)

    for name in ("scripts", "results", "logs", "code"):
        (exp_dir / name).mkdir(exist_ok=True)

    # Capture git snapshot at round start for provenance tracking
    repo_root = config.get("repo_root") or str(Path(__file__).resolve().parents[2])
    git_snapshot = _capture_git_snapshot(repo_root)
    _write_if_missing(
        exp_dir / "code" / "git_snapshot.json",
        json.dumps(git_snapshot, ensure_ascii=False, indent=2) + "\n",
    )
    if git_snapshot.get("dirty"):
        _save_working_tree_patch(exp_dir, repo_root)

    _write_if_missing(exp_dir / "plan.md", _render_plan(benchmark, round_id, hypothesis or {}, config))
    _write_if_missing(exp_dir / "design.md", _render_design(hypothesis or {}, git_snapshot))
    _write_if_missing(exp_dir / "thoughts.md", _render_thoughts({}, {}))
    _write_if_missing(exp_dir / "report.md", _render_report({}, {}))
    _write_if_missing(exp_dir / "current_status.md", _render_status("running", hypothesis or {}, config))
    return exp_dir


def finalize_experiment_dir(
    path: str | Path,
    results: dict[str, Any] | None,
    analysis: dict[str, Any] | None,
    log_path: str | Path | None,
    script_path: str | Path | None,
) -> Path:
    """Write round-end artifacts without disturbing existing files."""
    exp_dir = Path(path)
    exp_dir.mkdir(parents=True, exist_ok=True)
    results = results or {}
    analysis = analysis or {}

    for name in ("scripts", "results", "logs", "code"):
        (exp_dir / name).mkdir(exist_ok=True)

    _materialize_results(exp_dir, results)
    _materialize_script(exp_dir, script_path, results)
    _materialize_logs(exp_dir, log_path, results, analysis)
    _materialize_patch(exp_dir, results)

    _write_text(exp_dir / "report.md", _render_report(results, analysis))
    _write_text(exp_dir / "thoughts.md", _render_thoughts(results, analysis))

    verdict = str((results.get("gate_decision") or {}).get("verdict") or "completed").lower()
    _write_status(
        exp_dir / "current_status.md",
        _render_status(verdict, results.get("hypothesis", {}), results.get("config", {}), results, analysis),
    )
    return exp_dir


def _compact_task_result(task_result: dict[str, Any]) -> dict[str, Any]:
    """Return a compact per-task artifact payload without huge trace blobs."""
    passed = bool(task_result.get("passed", False))
    return {
        "task_id": task_result.get("label"),
        "label": task_result.get("label"),
        "task_name": task_result.get("task_name"),
        "variant": task_result.get("variant"),
        "passed": passed,
        "completed": task_result.get("completed", False),
        # failure_reason is diagnostic metadata for failed tasks only.
        # Keep it null for passed tasks so per-task artifacts stay contract-consistent
        # with SOPBench success semantics.
        "failure_reason": None if passed else task_result.get("failure_reason"),
        "error": task_result.get("error"),
        "error_type": task_result.get("error_type"),
        "elapsed_seconds": task_result.get("elapsed_seconds"),
        "steps_taken": task_result.get("steps_taken"),
        "status": task_result.get("status"),
        "llm_usage": task_result.get("llm_usage"),
        "outcome": task_result.get("outcome"),
    }



def _materialize_phase_task_results(exp_dir: Path, phase_details: dict[str, Any]) -> None:
    """Write per-phase per-task artifacts for downstream audit and monitoring."""
    results_dir = exp_dir / "results"
    for phase in ("smoke", "poc", "full"):
        details = phase_details.get(phase) or {}
        task_results = details.get("task_results") or []
        if not task_results:
            continue

        compact_results = [_compact_task_result(tr) for tr in task_results]
        total_tasks = details.get("total_tasks", len(compact_results))
        passed = details.get("passed", sum(1 for tr in compact_results if tr.get("passed")))
        failed = details.get("failed", sum(1 for tr in compact_results if not tr.get("passed")))
        completed = details.get("completed", sum(1 for tr in compact_results if tr.get("completed")))
        score = details.get("score")
        if score is None:
            score = (passed / total_tasks) if total_tasks else 0.0
        per_task_payload = {
            "phase": phase,
            "score": score,
            "elapsed_seconds": details.get("elapsed_seconds"),
            "total_tasks": total_tasks,
            "passed": passed,
            "failed": failed,
            "completed": completed,
            "completion_rate": details.get("completion_rate"),
            "error_breakdown": details.get("error_breakdown", {}),
            "failure_classification": details.get("failure_classification", {}),
            "timestamp": details.get("timestamp"),
            "per_task": compact_results,
        }
        checkpoint_payload = {
            tr.get("task_id") or tr.get("label") or f"{phase}_{idx}": tr
            for idx, tr in enumerate(compact_results)
        }

        per_task_target = results_dir / f"per_task_{phase}.json"
        checkpoint_target = results_dir / f"checkpoint_{phase}.json"
        per_task_target.write_text(json.dumps(per_task_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checkpoint_target.write_text(json.dumps(checkpoint_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")



def _materialize_results(exp_dir: Path, results: dict[str, Any]) -> None:
    round_result_payload = {k: v for k, v in results.items() if k != "phase_details"}
    payloads = {
        "round_result.json": round_result_payload,
        "phase_scores.json": results.get("phase_scores", {}),
        "phase_analyses.json": results.get("phase_analyses", {}),
        "telescope_summary.json": results.get("telescope_summary", {}),
        "deep_analysis.json": results.get("deep_analysis", {}),
        "sota_scan.json": results.get("sota_scan", {}),
    }
    for filename, payload in payloads.items():
        target = exp_dir / "results" / filename
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _materialize_phase_task_results(exp_dir, results.get("phase_details", {}))


def _materialize_script(exp_dir: Path, script_path: str | Path | None, results: dict[str, Any]) -> None:
    target = exp_dir / "scripts" / "run.sh"
    if target.exists():
        return
    if script_path and Path(script_path).exists():
        shutil.copy2(script_path, target)
        return
    config = results.get("config", {})
    hypothesis = results.get("hypothesis", {})
    auth_env = config.get("llm_auth_env") or "API_KEY"
    api_key_line = None
    if config.get("llm_url"):
        api_key_line = f"  --api-key \"${{{auth_env}:?Set {auth_env} env var}}\" \\"
    fallback_api_base = config.get("fallback_llm_url") or config.get("fallback_api_base") or ""
    fallback_api_key_env = config.get("fallback_llm_auth_env") or auth_env

    # Read baked commit hash from git_snapshot.json if available
    git_commit = "unknown"
    git_snapshot_path = exp_dir / "code" / "git_snapshot.json"
    if git_snapshot_path.exists():
        try:
            snap = json.loads(git_snapshot_path.read_text(encoding="utf-8"))
            git_commit = snap.get("commit_short") or snap.get("commit", "unknown")
        except Exception:
            pass

    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        f"# Autogenerated rerun stub for {hypothesis.get('name', 'autoresearch_round')}",
        f"# Generated at {datetime.now(timezone.utc).isoformat()}",
        f"# Project dir: {config.get('project_dir', '')}",
        f"# Benchmark: {config.get('benchmark', '')}",
        f"# Git commit: {git_commit}",
        "",
        "export PYTHONPATH='${PYTHONPATH:-" + str(config.get("project_dir", ".")) + "}'",
        "",
        "python -m engine.autoresearch.run_autoresearch \\",
        f"  --project-dir '{config.get('project_dir', '.')}' \\",
        f"  --model '{config.get('llm_model', '')}' \\",
        f"  --api-base '{config.get('llm_url', '')}' \\",
        api_key_line,
        (f"  --fallback-api-base '{fallback_api_base}' \\" if fallback_api_base else None),
        (f"  --fallback-api-key \"${{{fallback_api_key_env}:?Set {fallback_api_key_env} env var}}\" \\" if fallback_api_base else None),
        f"  --tasks-path '{config.get('tasks_path', 'data/bank_tasks.json')}' \\",
        f"  --max-steps {config.get('max_steps', 18)} \\",
        f"  --max-rounds {config.get('max_rounds', 10)} \\",
        f"  --baseline {config.get('baseline_score', 0.0)} \\",
        f"  --threshold {config.get('target_threshold', 0.0)}",
        "",
        "# Hypothesis snapshot (complete parameters for reproduction):",
        f"cat <<'HYPOTHESIS_JSON'\n{json.dumps(hypothesis, ensure_ascii=False, indent=2)}\nHYPOTHESIS_JSON",
        "",
        "# Modifications applied:",
        f"cat <<'MODIFICATIONS_JSON'\n{json.dumps(hypothesis.get('modifications', {}), ensure_ascii=False, indent=2)}\nMODIFICATIONS_JSON",
    ]
    lines = [line for line in lines if line is not None]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    target.chmod(0o755)


def _materialize_logs(exp_dir: Path, log_path: str | Path | None, results: dict[str, Any], analysis: dict[str, Any]) -> None:
    target = exp_dir / "logs" / "run.log.gz"
    if target.exists():
        return
    if log_path and Path(log_path).exists():
        with Path(log_path).open("rb") as src, gzip.open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        return
    fallback = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "No external log_path was provided; this gzip contains synthesized round context.",
        "results": results,
        "analysis": analysis,
    }
    with gzip.open(target, "wt", encoding="utf-8") as handle:
        handle.write(json.dumps(fallback, ensure_ascii=False, indent=2))
        handle.write("\n")


def _save_working_tree_patch(exp_dir: Path, repo_dir: str | Path) -> None:
    """Save the full working-tree diff to ``code/working_tree.patch``."""
    target = exp_dir / "code" / "working_tree.patch"
    if target.exists():
        return
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "diff", "--binary", "HEAD"],
            capture_output=True, text=True, check=False, timeout=30,
        )
        diff_text = proc.stdout if proc.returncode == 0 else ""
    except Exception as exc:
        diff_text = f"# git diff unavailable: {exc}\n"
    if not diff_text.strip():
        diff_text = "# No working-tree diff detected.\n"
    target.write_text(diff_text, encoding="utf-8")


def _materialize_patch(exp_dir: Path, results: dict[str, Any]) -> None:
    target = exp_dir / "code" / "changes.patch"
    if target.exists():
        return
    config = results.get("config", {}) or {}
    repo_dir = config.get("repo_root") or config.get("project_dir", ".")
    repo_dir = str(Path(repo_dir).resolve())
    try:
        proc = subprocess.run(
            ["git", "-C", repo_dir, "diff", "--binary", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        diff_text = proc.stdout if proc.returncode == 0 else ""
    except Exception as exc:
        diff_text = f"# git diff unavailable: {exc}\n"
    if not diff_text.strip():
        diff_text = "# No working-tree diff detected at finalize time.\n"
    target.write_text(diff_text, encoding="utf-8")


def _render_plan(benchmark: str, round_id: int, hypothesis: dict[str, Any], config: dict[str, Any]) -> str:
    return "\n".join([
        f"# Plan — {benchmark} R{round_id}",
        "",
        f"- Benchmark: {benchmark}",
        f"- Round: R{round_id}",
        f"- Hypothesis: {hypothesis.get('name', 'unknown')}",
        f"- Description: {hypothesis.get('description', '')}",
        f"- Rationale: {hypothesis.get('rationale', '')}",
        f"- Expected direction: {hypothesis.get('expected_direction', '')}",
        "",
        "## Config",
        "```json",
        json.dumps(config, ensure_ascii=False, indent=2),
        "```",
        "",
    ])


def _render_design(hypothesis: dict[str, Any], git_snapshot: dict[str, Any] | None = None) -> str:
    modifications = hypothesis.get("modifications", {})
    git_snapshot = git_snapshot or {}
    commit = git_snapshot.get("commit", "unknown")
    commit_short = git_snapshot.get("commit_short", "unknown")
    branch = git_snapshot.get("branch", "unknown")
    dirty = git_snapshot.get("dirty", False)
    dirty_marker = " (dirty)" if dirty else ""

    return "\n".join([
        f"# Design — {hypothesis.get('name', 'unknown')}",
        "",
        f"{hypothesis.get('description', '')}",
        "",
        "## Source code",
        f"- Commit: {commit}{dirty_marker}",
        f"- Short: {commit_short}",
        f"- Branch: {branch}",
        *(["- NOTE: working tree had uncommitted changes; see code/working_tree.patch"] if dirty else []),
        "",
        "## Modifications",
        "```json",
        json.dumps(modifications, ensure_ascii=False, indent=2),
        "```",
        "",
    ])


def _render_report(results: dict[str, Any], analysis: dict[str, Any]) -> str:
    gate = results.get("gate_decision", {})
    hypothesis = results.get("hypothesis", {})
    config = results.get("config", {})
    phase_scores = results.get("phase_scores", {})
    phase_analyses = results.get("phase_analyses", {})
    deep_analysis = results.get("deep_analysis", {})
    next_step = (
        results.get("next_step")
        or analysis.get("next_step")
        or deep_analysis.get("question_5_next_action")
        or deep_analysis.get("recommended_next_move")
        or "Review the phase analyses and decide whether to iterate, accept, or stop."
    )
    baseline = {
        "baseline_score": config.get("baseline_score"),
        "target_threshold": config.get("target_threshold"),
        "benchmark": config.get("benchmark"),
    }
    result_summary = {
        "metrics": results.get("metrics", {}),
        "phase_scores": phase_scores,
        "per_category_breakdown": results.get("per_category_breakdown", results.get("failure_distribution", {})),
        "sample_size": results.get("sample_size", analysis.get("sample_size", "")),
        "phase_analyses": phase_analyses,
        "telescope_summary": results.get("telescope_summary", {}),
        "deep_analysis": results.get("deep_analysis", {}),
        "analysis": analysis,
    }
    return "\n".join([
        "# Report",
        "",
        "## Experiment ID and timestamp",
        f"- Experiment ID: {config.get('experiment_id') or config.get('round_id') or results.get('experiment_id', '')}",
        f"- Timestamp (UTC): {datetime.now(timezone.utc).isoformat()}",
        f"- Benchmark: {config.get('benchmark', '')}",
        f"- Elapsed seconds: {results.get('elapsed_seconds', 0.0)}",
        f"- Cost USD: {results.get('cost_usd', 0.0)}",
        "",
        "## Hypothesis",
        f"- Name: {hypothesis.get('name', '')}",
        f"- Description: {hypothesis.get('description', '')}",
        f"- Rationale: {hypothesis.get('rationale', '')}",
        f"- Expected direction: {hypothesis.get('expected_direction', '')}",
        "",
        "## Change summary",
        "```json",
        json.dumps(hypothesis.get("modifications", results.get("change_summary", {})), ensure_ascii=False, indent=2),
        "```",
        "",
        "## Baseline comparison",
        "```json",
        json.dumps(baseline, ensure_ascii=False, indent=2),
        "```",
        "",
        "## Results (metrics, per-category breakdown, sample size)",
        "```json",
        json.dumps(result_summary, ensure_ascii=False, indent=2),
        "```",
        "",
        "## Verdict",
        f"- Verdict: {gate.get('verdict', 'PENDING_REVIEW')}",
        f"- Confidence: {gate.get('confidence', '')}",
        "",
        "## Reason",
        f"- Reason: {gate.get('reason', analysis.get('reason', ''))}",
        "",
        "## Next step",
        f"- Next step: {next_step}",
        "",
        "## Score comparison with previous rounds",
        "```json",
        json.dumps(results.get("score_comparison", {}), ensure_ascii=False, indent=2),
        "```",
        "",
        "## Failure breakdown",
        "```json",
        json.dumps(results.get("failure_distribution", {}), ensure_ascii=False, indent=2),
        "```",
        "",
        "## Conclusions",
        f"- Summary: {analysis.get('summary', '')}",
        "",
    ])


def _render_thoughts(results: dict[str, Any], analysis: dict[str, Any]) -> str:
    return "\n".join([
        "# Thoughts",
        "",
        "## Telescope Summary",
        "```json",
        json.dumps(results.get("telescope_summary", {}), ensure_ascii=False, indent=2),
        "```",
        "",
        "## Deep Analysis",
        "```json",
        json.dumps(results.get("deep_analysis", {}), ensure_ascii=False, indent=2),
        "```",
        "",
        "## Post-round analysis",
        "```json",
        json.dumps(results.get("post_round_analysis", analysis.get("post_round_analysis", {})), ensure_ascii=False, indent=2),
        "```",
        "",
        "## Extra Analysis",
        "```json",
        json.dumps(analysis, ensure_ascii=False, indent=2),
        "```",
        "",
    ])


def _render_status(
    state: str,
    hypothesis: dict[str, Any],
    config: dict[str, Any],
    results: dict[str, Any] | None = None,
    analysis: dict[str, Any] | None = None,
) -> str:
    results = results or {}
    analysis = analysis or {}
    deep_analysis = results.get("deep_analysis", {})
    next_step = (
        results.get("next_step")
        or analysis.get("next_step")
        or deep_analysis.get("question_5_next_action")
        or deep_analysis.get("recommended_next_move")
        or ""
    )
    return "\n".join([
        "# Current Status",
        "",
        f"status: {state}",
        f"updated_at: {datetime.now(timezone.utc).isoformat()}",
        f"experiment_id: {config.get('experiment_id') or config.get('round_id', '')}",
        f"hypothesis: {hypothesis.get('name', '')}",
        f"benchmark: {config.get('benchmark', '')}",
        f"round: {config.get('round_id', '')}",
        f"progress: {results.get('progress', analysis.get('progress', ''))}",
        f"verdict: {(results.get('gate_decision') or {}).get('verdict', '')}",
        f"reason: {(results.get('gate_decision') or {}).get('reason', '')}",
        "",
        "## Blockers",
        f"- {analysis.get('blockers', results.get('blockers', ''))}",
        "",
        "## Notes",
        f"- expected_direction: {hypothesis.get('expected_direction', '')}",
        f"- evidence_summary: {(results.get('deep_analysis') or {}).get('evidence_summary', analysis.get('evidence_summary', ''))}",
        f"- next_step: {next_step}",
        "",
    ])


def _slug(value: str) -> str:
    cleaned = [ch.lower() if ch.isalnum() else "-" for ch in value.strip()]
    slug = "".join(cleaned).strip("-")
    return slug or "default"


def _write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.write_text(content, encoding="utf-8")


def _write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def _write_status(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")

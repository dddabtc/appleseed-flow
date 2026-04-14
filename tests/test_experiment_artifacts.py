import json
from pathlib import Path

from engine.autoresearch.experiment_artifacts import (
    finalize_experiment_dir,
    init_experiment_dir,
    _capture_git_snapshot,
)
from engine.autoresearch.evaluate_fn import EvaluateFn


def _task(
    label: str,
    *,
    passed: bool,
    completed: bool,
    task_name: str = "demo_task",
    failure_reason: str | None = None,
) -> dict:
    return {
        "label": label,
        "task_name": task_name,
        "variant": 0,
        "passed": passed,
        "completed": completed,
        "failure_reason": failure_reason if failure_reason is not None else (None if passed else "demo_failure"),
        "error": None,
        "error_type": None,
        "elapsed_seconds": 1.23,
        "steps_taken": 3,
        "status": "completed",
        "llm_usage": {"calls": 1, "total_tokens": 10, "cost_usd": 0.01},
        "outcome": {"passed": passed},
        "conversation_history": [{"role": "assistant", "content": "huge blob"}],
        "_tool_calls": [{"tool": "x"}],
        "_task_data": {"secret": "ignore"},
    }


def test_finalize_writes_per_task_and_checkpoint_artifacts(tmp_path: Path):
    exp_dir = tmp_path / "R0"
    results = {
        "round_num": 0,
        "phase_scores": {"smoke": 1.0, "full": 0.5},
        "telescope_summary": {"final_score": 0.5},
        "phase_details": {
            "smoke": {
                "score": 1.0,
                "total_tasks": 1,
                "passed": 1,
                "failed": 0,
                "completed": 1,
                "completion_rate": 1.0,
                "task_results": [_task("smoke_task_v0", passed=True, completed=True)],
            },
            "full": {
                "score": 0.5,
                "total_tasks": 2,
                "passed": 1,
                "failed": 1,
                "completed": 1,
                "completion_rate": 0.5,
                "task_results": [
                    _task("full_task_v0", passed=True, completed=True),
                    _task("full_task_v1", passed=False, completed=False),
                ],
            },
        },
        "gate_decision": {"verdict": "ACCEPT", "confidence": "high", "reason": "ok", "details": {}},
    }

    finalize_experiment_dir(exp_dir, results, {}, None, None)

    per_task_full = json.loads((exp_dir / "results" / "per_task_full.json").read_text())
    checkpoint_full = json.loads((exp_dir / "results" / "checkpoint_full.json").read_text())
    per_task_smoke = json.loads((exp_dir / "results" / "per_task_smoke.json").read_text())
    round_result = json.loads((exp_dir / "results" / "round_result.json").read_text())

    assert per_task_full["phase"] == "full"
    assert per_task_full["score"] == 0.5
    assert per_task_full["total_tasks"] == 2
    assert per_task_full["passed"] == 1
    assert per_task_full["failed"] == 1
    assert len(per_task_full["per_task"]) == 2
    assert per_task_full["per_task"][0]["task_id"] == "full_task_v0"
    assert per_task_full["per_task"][0]["failure_reason"] is None
    assert "conversation_history" not in per_task_full["per_task"][0]
    assert "_tool_calls" not in per_task_full["per_task"][0]

    assert set(checkpoint_full.keys()) == {"full_task_v0", "full_task_v1"}
    assert checkpoint_full["full_task_v1"]["passed"] is False
    assert per_task_smoke["passed"] == 1

    assert "phase_details" not in round_result
    assert round_result["phase_scores"]["full"] == 0.5


def test_evaluate_fn_persists_checkpoint_per_task_and_phase_summary(monkeypatch, tmp_path: Path):
    fake_tasks = [
        {"task_name": "demo", "variant_index": 0},
        {"task_name": "demo", "variant_index": 1},
    ]

    monkeypatch.setattr("engine.autoresearch.evaluate_fn.load_bank_tasks", lambda path: {"demo": fake_tasks})
    monkeypatch.setattr("engine.autoresearch.evaluate_fn.flatten_tasks", lambda tasks: fake_tasks)

    eval_fn = EvaluateFn(tasks_path=str(tmp_path / "tasks.json"), project_dir=str(tmp_path))
    eval_fn.set_artifact_dir(tmp_path / "R0")
    monkeypatch.setattr(eval_fn, "_wire_llm", lambda: object())

    results = [
        _task("demo_v0", passed=True, completed=True, task_name="demo"),
        _task("demo_v1", passed=False, completed=False, task_name="demo"),
    ]

    call_index = {"n": 0}

    def fake_run_single_task(*args, **kwargs):
        idx = call_index["n"]
        if idx == 1:
            checkpoint_only = json.loads((tmp_path / "R0" / "results" / "checkpoint_smoke.json").read_text())
            assert set(checkpoint_only.keys()) == {"demo_v0"}
            assert not (tmp_path / "R0" / "results" / "per_task_smoke.json").exists()
        call_index["n"] += 1
        return results[idx]

    monkeypatch.setattr(eval_fn, "_run_single_task", fake_run_single_task)

    score, details = eval_fn(count=2, mode="smoke", hypothesis={})

    checkpoint = json.loads((tmp_path / "R0" / "results" / "checkpoint_smoke.json").read_text())
    per_task = json.loads((tmp_path / "R0" / "results" / "per_task_smoke.json").read_text())

    assert score == 0.5
    assert details["passed"] == 1
    assert set(checkpoint.keys()) == {"demo_v0", "demo_v1"}
    assert per_task["phase"] == "smoke"
    assert per_task["score"] == 0.5
    assert per_task["passed"] == 1
    assert per_task["failed"] == 1
    assert len(per_task["per_task"]) == 2


def test_finalize_backfills_missing_score_overwrites_existing_results_and_clears_passed_failure_reason(tmp_path: Path):
    exp_dir = tmp_path / "R0"
    results_dir = exp_dir / "results"
    results_dir.mkdir(parents=True)

    # Seed stale artifacts that finalize should overwrite.
    (results_dir / "per_task_full.json").write_text(json.dumps({"score": None, "passed": 0}) + "\n")
    (results_dir / "round_result.json").write_text(json.dumps({"elapsed_seconds": 0.0}) + "\n")

    results = {
        "round_num": 0,
        "elapsed_seconds": 12.5,
        "phase_scores": {"full": 0.5},
        "phase_details": {
            "full": {
                # Intentionally omit score to exercise backfill logic.
                "total_tasks": 2,
                "task_results": [
                    _task("full_task_v0", passed=True, completed=False, failure_reason="agent_did_not_complete"),
                    _task("full_task_v1", passed=False, completed=False),
                ],
            },
        },
        "gate_decision": {"verdict": "ACCEPT", "confidence": "high", "reason": "ok", "details": {}},
    }

    finalize_experiment_dir(exp_dir, results, {}, None, None)

    per_task_full = json.loads((results_dir / "per_task_full.json").read_text())
    round_result = json.loads((results_dir / "round_result.json").read_text())

    assert per_task_full["score"] == 0.5
    assert per_task_full["passed"] == 1
    assert per_task_full["failed"] == 1
    assert per_task_full["per_task"][0]["passed"] is True
    assert per_task_full["per_task"][0]["completed"] is False
    assert per_task_full["per_task"][0]["failure_reason"] is None
    assert round_result["elapsed_seconds"] == 12.5


def test_capture_git_snapshot_returns_commit_info():
    """_capture_git_snapshot should return real commit data for appleseed-flow itself."""
    repo_root = Path(__file__).resolve().parents[1]
    snap = _capture_git_snapshot(repo_root)

    assert snap["commit"] != "unknown"
    assert len(snap["commit"]) == 40
    assert snap["commit_short"] != "unknown"
    assert snap["branch"] != "unknown"
    assert isinstance(snap["dirty"], bool)
    assert "captured_at" in snap


def test_init_experiment_dir_writes_git_snapshot(tmp_path: Path):
    """init_experiment_dir should create code/git_snapshot.json with a real commit."""
    repo_root = str(Path(__file__).resolve().parents[1])
    config = {"project_dir": str(tmp_path), "repo_root": repo_root}
    exp_dir = init_experiment_dir("test-bench", 0, {"name": "test_hyp"}, config)

    snapshot_path = exp_dir / "code" / "git_snapshot.json"
    assert snapshot_path.exists()

    snap = json.loads(snapshot_path.read_text())
    assert snap["commit"] != "unknown"
    assert len(snap["commit"]) == 40

    design_text = (exp_dir / "design.md").read_text()
    assert snap["commit"] in design_text
    assert "## Source code" in design_text


def test_init_experiment_dir_non_git_dir_graceful(tmp_path: Path):
    """If repo_root is not a git repo, snapshot should degrade gracefully."""
    non_git = tmp_path / "not_a_repo"
    non_git.mkdir()
    config = {"project_dir": str(tmp_path), "repo_root": str(non_git)}
    exp_dir = init_experiment_dir("test-bench", 0, {"name": "test_hyp"}, config)

    snap = json.loads((exp_dir / "code" / "git_snapshot.json").read_text())
    assert snap["commit"] == "unknown"
    assert snap["dirty"] is False

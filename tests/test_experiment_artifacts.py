import json
from pathlib import Path

from engine.autoresearch.experiment_artifacts import finalize_experiment_dir
from engine.autoresearch.evaluate_fn import EvaluateFn


def _task(label: str, *, passed: bool, completed: bool, task_name: str = "demo_task") -> dict:
    return {
        "label": label,
        "task_name": task_name,
        "variant": 0,
        "passed": passed,
        "completed": completed,
        "failure_reason": None if passed else "demo_failure",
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
    assert per_task_full["total_tasks"] == 2
    assert per_task_full["passed"] == 1
    assert per_task_full["failed"] == 1
    assert len(per_task_full["per_task"]) == 2
    assert per_task_full["per_task"][0]["task_id"] == "full_task_v0"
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
            interim = json.loads((tmp_path / "R0" / "results" / "per_task_smoke.json").read_text())
            assert interim["phase"] == "smoke"
            assert interim["total_tasks"] == 1
            assert interim["passed"] == 1
            assert len(interim["per_task"]) == 1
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
    assert per_task["passed"] == 1
    assert per_task["failed"] == 1
    assert len(per_task["per_task"]) == 2

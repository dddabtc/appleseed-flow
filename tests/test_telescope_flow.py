"""Tests for telescope flow progression logic."""

from __future__ import annotations

from pathlib import Path

import pytest

from engine.runner import FlowRunner
from engine.state import SQLiteStateStore
from engine.steps.tool_call import clear_tools, register_tool

FLOW_PATH = str(Path(__file__).resolve().parents[1] / "flows" / "autoresearch-telescope.yaml")


@pytest.fixture
def runner(tmp_path):
    store = SQLiteStateStore(tmp_path / "test.db")
    r = FlowRunner(store=store)
    yield r
    r.close()
    clear_tools()


@pytest.fixture
def base_inputs():
    return {
        "selected_hypothesis": {"name": "test-hypothesis"},
        "smoke_size": 5,
        "poc_size": 20,
        "full_size": 134,
        "stop_after_phase": None,
        "max_diagnose_retries": 1,
    }


def _register_telescope_tools(*, phases: dict[str, dict], finalizer=None):
    calls: list[tuple[str, str]] = []

    def evaluate_batch(inp):
        phase = inp["phase"]
        calls.append(("evaluate_batch", phase))
        return dict(phases[phase])

    def diagnose_failures(inp):
        phase = inp["phase"]
        calls.append(("diagnose_failures", phase))
        cfg = phases[phase]
        return {
            "should_retry": cfg.get("should_retry", False),
            f"diagnose_{phase}": {"phase": phase, "retry": cfg.get("should_retry", False)},
        }

    def retry_phase(inp):
        phase = inp["phase"]
        calls.append(("retry_phase", phase))
        return {"retried_phase": phase}

    def telescope_finalize(inp):
        calls.append(("telescope_finalize", inp.get("stopped_at", "")))
        if finalizer is not None:
            return finalizer(inp)
        stopped_at = inp.get("stopped_at")
        return {
            "verdict": "finalized",
            "stopped_at": stopped_at,
        }

    clear_tools()
    register_tool("evaluate_batch", evaluate_batch)
    register_tool("diagnose_failures", diagnose_failures)
    register_tool("retry_phase", retry_phase)
    register_tool("telescope_finalize", telescope_finalize)
    return calls


def test_smoke_pass_advances_to_poc(runner, base_inputs):
    calls = _register_telescope_tools(
        phases={
            "smoke": {
                "smoke_score": 1.0,
                "smoke_details": {"passed": 5},
                "has_signal": True,
                "phase_recommendation": "poc",
            },
            "poc": {
                "poc_score": 0.9,
                "poc_details": {"passed": 18},
                "viable_for_scale": False,
                "phase_recommendation": "abort",
            },
        }
    )

    state = runner.run(flow_path=FLOW_PATH, inputs=base_inputs)

    assert state.status == "completed"
    assert ("evaluate_batch", "smoke") in calls
    assert ("evaluate_batch", "poc") in calls


def test_poc_pass_advances_to_full(runner, base_inputs):
    calls = _register_telescope_tools(
        phases={
            "smoke": {
                "smoke_score": 1.0,
                "smoke_details": {"passed": 5},
                "has_signal": True,
                "phase_recommendation": "poc",
            },
            "poc": {
                "poc_score": 0.95,
                "poc_details": {"passed": 19},
                "viable_for_scale": True,
                "phase_recommendation": "iterate_poc",
                "should_retry": True,
            },
            "full": {
                "full_score": 0.91,
                "full_details": {"passed": 122},
                "phase_recommendation": "accept",
            },
        }
    )

    state = runner.run(flow_path=FLOW_PATH, inputs=base_inputs)

    assert state.status == "completed"
    assert ("retry_phase", "poc") in calls
    assert ("evaluate_batch", "full") in calls


def test_smoke_failure_aborts_before_poc(runner, base_inputs):
    calls = _register_telescope_tools(
        phases={
            "smoke": {
                "smoke_score": 0.0,
                "smoke_details": {"passed": 0},
                "has_signal": False,
                "phase_recommendation": "abort",
            },
        }
    )

    state = runner.run(flow_path=FLOW_PATH, inputs=base_inputs)

    assert state.status == "completed"
    assert ("evaluate_batch", "smoke") in calls
    assert ("evaluate_batch", "poc") not in calls
    assert state.data["stopped_at"] == "smoke"


def test_poc_failure_aborts_before_full(runner, base_inputs):
    calls = _register_telescope_tools(
        phases={
            "smoke": {
                "smoke_score": 1.0,
                "smoke_details": {"passed": 5},
                "has_signal": True,
                "phase_recommendation": "poc",
            },
            "poc": {
                "poc_score": 0.6,
                "poc_details": {"passed": 12},
                "viable_for_scale": False,
                "phase_recommendation": "abort",
            },
        }
    )

    state = runner.run(flow_path=FLOW_PATH, inputs=base_inputs)

    assert state.status == "completed"
    assert ("evaluate_batch", "poc") in calls
    assert ("evaluate_batch", "full") not in calls
    assert state.data["stopped_at"] == "poc"


def test_full_completion_produces_verdict(runner, base_inputs):
    calls = _register_telescope_tools(
        phases={
            "smoke": {
                "smoke_score": 1.0,
                "smoke_details": {"passed": 5},
                "has_signal": True,
                "phase_recommendation": "poc",
            },
            "poc": {
                "poc_score": 0.95,
                "poc_details": {"passed": 19},
                "viable_for_scale": True,
                "phase_recommendation": "iterate_poc",
            },
            "full": {
                "full_score": 0.93,
                "full_details": {"passed": 125},
                "phase_recommendation": "accept",
            },
        },
        finalizer=lambda inp: {
            "verdict": "ACCEPT",
            "stopped_at": inp.get("stopped_at", ""),
        },
    )

    state = runner.run(flow_path=FLOW_PATH, inputs=base_inputs)

    assert state.status == "completed"
    assert ("evaluate_batch", "full") in calls
    assert state.data["verdict"] == "ACCEPT"

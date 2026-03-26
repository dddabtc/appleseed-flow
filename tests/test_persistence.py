"""Tests for engine.persistence — file-based execution persistence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.persistence import PersistenceManager


def _make_pm(tmp_path: Path, **overrides) -> PersistenceManager:
    config = {
        "root_dir": str(tmp_path / "runs"),
        "ledger_file": "ledger.jsonl",
        "status_file": "status.json",
        "checkpoint_every_step": True,
        "resume": True,
        "artifact_policy": "all",
        **overrides,
    }
    return PersistenceManager(config, flow_id="test-flow")


# ── Schema validation ────────────────────────────────────────────────

def test_persistence_schema_valid():
    """config.persistence should pass schema validation."""
    from engine.schema import validate_flow

    flow = {
        "flow": {
            "id": "schema-test",
            "version": "1.0",
            "config": {
                "persistence": {
                    "root_dir": "./runs/test",
                    "resume": True,
                    "artifact_policy": "on_error",
                }
            },
            "steps": [
                {"id": "done", "name": "Done", "type": "noop", "terminal": True}
            ],
        }
    }
    validate_flow(flow)  # should not raise


def test_persistence_schema_invalid_artifact_policy():
    """Invalid artifact_policy should fail validation."""
    from engine.schema import FlowValidationError, validate_flow

    flow = {
        "flow": {
            "id": "bad-policy",
            "version": "1.0",
            "config": {
                "persistence": {"artifact_policy": "banana"}
            },
            "steps": [
                {"id": "done", "name": "Done", "type": "noop", "terminal": True}
            ],
        }
    }
    with pytest.raises(FlowValidationError):
        validate_flow(flow)


# ── Directory creation ───────────────────────────────────────────────

def test_init_creates_dirs(tmp_path):
    pm = _make_pm(tmp_path)
    assert pm.root_dir.exists()
    assert pm.artifacts_dir.exists()


def test_disabled_skips_dirs(tmp_path):
    pm = PersistenceManager(None, flow_id="nope")
    assert not pm.enabled


# ── Ledger ───────────────────────────────────────────────────────────

def test_append_ledger(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("exec-1")
    pm.append_ledger({"event": "started"})
    pm.append_ledger({"event": "step_done", "step_id": "s1"})

    lines = pm.ledger_path.read_text().strip().split("\n")
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["event"] == "started"
    assert first["flow_id"] == "test-flow"
    assert first["execution_id"] == "exec-1"
    assert "timestamp" in first

    second = json.loads(lines[1])
    assert second["event"] == "step_done"
    assert second["step_id"] == "s1"


def test_append_ledger_is_append_only(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("exec-1")
    pm.append_ledger({"event": "a"})
    pm.append_ledger({"event": "b"})
    pm.append_ledger({"event": "c"})
    lines = pm.ledger_path.read_text().strip().split("\n")
    assert len(lines) == 3


def test_disabled_ledger_noop(tmp_path):
    pm = PersistenceManager(None, flow_id="nope")
    pm.append_ledger({"event": "should_not_write"})
    # no crash, no file created


# ── Status ───────────────────────────────────────────────────────────

class FakeState:
    def to_dict(self):
        return {"execution_id": "e1", "status": "running", "step": 3}


def test_write_status(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    pm.write_status(FakeState())
    data = json.loads(pm.status_path.read_text())
    assert data["execution_id"] == "e1"
    assert data["status"] == "running"


def test_write_status_overwrites(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")

    class State1:
        def to_dict(self):
            return {"execution_id": "e1", "status": "running"}

    class State2:
        def to_dict(self):
            return {"execution_id": "e1", "status": "completed"}

    pm.write_status(State1())
    pm.write_status(State2())
    data = json.loads(pm.status_path.read_text())
    assert data["status"] == "completed"


# ── Artifacts ────────────────────────────────────────────────────────

def test_save_artifact_dict(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    path = pm.save_artifact("result.json", {"score": 0.67})
    assert path is not None
    assert path.exists()
    data = json.loads(path.read_text())
    assert data["score"] == 0.67


def test_save_artifact_string(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    path = pm.save_artifact("log.txt", "hello world")
    assert path.read_text() == "hello world"


def test_artifact_none_policy(tmp_path):
    pm = _make_pm(tmp_path, artifact_policy="none")
    pm.bind_execution("e1")
    path = pm.save_artifact("result.json", {"a": 1})
    assert path is None


def test_artifact_subdirs(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    path = pm.save_artifact("round/001/metrics.json", {"pass_rate": 0.65})
    assert path is not None
    assert path.exists()


# ── Resume detection ─────────────────────────────────────────────────

def test_detect_resume_running(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    pm.status_path.write_text(json.dumps({
        "execution_id": "e1",
        "status": "running",
    }))
    result = pm.detect_resume()
    assert result == "e1"


def test_detect_resume_completed(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    pm.status_path.write_text(json.dumps({
        "execution_id": "e1",
        "status": "completed",
    }))
    result = pm.detect_resume()
    assert result is None


def test_detect_resume_failed(tmp_path):
    pm = _make_pm(tmp_path)
    pm.bind_execution("e1")
    pm.status_path.write_text(json.dumps({
        "execution_id": "e1",
        "status": "failed",
    }))
    result = pm.detect_resume()
    assert result == "e1"


def test_detect_resume_no_file(tmp_path):
    pm = _make_pm(tmp_path)
    result = pm.detect_resume()
    assert result is None


def test_detect_resume_disabled(tmp_path):
    pm = _make_pm(tmp_path, resume=False)
    pm.bind_execution("e1")
    pm.status_path.write_text(json.dumps({
        "execution_id": "e1",
        "status": "running",
    }))
    result = pm.detect_resume()
    assert result is None

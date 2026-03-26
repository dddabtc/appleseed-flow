"""Tests for state persistence (SQLite backend)."""

import pytest

from engine.state import ExecutionState, SQLiteStateStore


@pytest.fixture
def store(tmp_path):
    s = SQLiteStateStore(tmp_path / "test.db")
    yield s
    s.close()


class TestSQLiteStateStore:
    def test_save_and_load_checkpoint(self, store):
        state = ExecutionState(
            execution_id="exec-1",
            flow_id="test-flow",
            flow_version="1.0",
            status="running",
            data={"key": "value"},
        )
        store.save_checkpoint("exec-1", state.to_dict())

        loaded = store.load_checkpoint("exec-1")
        assert loaded is not None
        assert loaded["flow_id"] == "test-flow"
        assert loaded["data"]["key"] == "value"

    def test_load_nonexistent(self, store):
        assert store.load_checkpoint("nope") is None

    def test_checkpoint_overwrite(self, store):
        store.save_checkpoint("exec-1", {"status": "running"})
        store.save_checkpoint("exec-1", {"status": "completed"})
        loaded = store.load_checkpoint("exec-1")
        assert loaded["status"] == "completed"

    def test_append_and_get_history(self, store):
        store.append_history("exec-1", {"step": "a", "phase": "pre"})
        store.append_history("exec-1", {"step": "a", "phase": "post"})
        store.append_history("exec-1", {"step": "b", "phase": "pre"})

        history = store.get_history("exec-1")
        assert len(history) == 3
        assert history[0]["step"] == "a"
        assert history[2]["step"] == "b"

    def test_history_isolation(self, store):
        store.append_history("exec-1", {"step": "a"})
        store.append_history("exec-2", {"step": "b"})
        assert len(store.get_history("exec-1")) == 1
        assert len(store.get_history("exec-2")) == 1

    def test_save_flow_snapshot(self, store):
        flow = {"flow": {"id": "test", "steps": []}}
        store.save_flow_snapshot("exec-1", flow)
        # Verify it doesn't raise on overwrite
        store.save_flow_snapshot("exec-1", flow)


class TestExecutionState:
    def test_roundtrip(self):
        state = ExecutionState(
            execution_id="e1",
            flow_id="f1",
            flow_version="1.0",
            data={"x": 42},
            cost_usd=1.5,
        )
        d = state.to_dict()
        restored = ExecutionState.from_dict(d)
        assert restored.execution_id == "e1"
        assert restored.data["x"] == 42
        assert restored.cost_usd == 1.5

    def test_defaults(self):
        state = ExecutionState(
            execution_id="e1",
            flow_id="f1",
            flow_version="1.0",
        )
        assert state.status == "pending"
        assert state.current_step_index == 0
        assert state.data == {}

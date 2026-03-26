"""Smoke test with real runner execution."""

from __future__ import annotations

from typing import Any

from engine.runner import FlowRunner


def smoke_test_flow(flow_data: dict[str, Any], inputs: dict[str, Any] | None = None, db_path: str = ':memory:') -> dict[str, Any]:
    runner = FlowRunner(db_path=db_path)
    try:
        state = runner.run(flow_data=flow_data, inputs=inputs or {})
        return {'status': state.status, 'execution_id': state.execution_id, 'data': state.data}
    finally:
        runner.close()

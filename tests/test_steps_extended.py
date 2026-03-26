import pytest

from engine.errors import FlowError
from engine.runner import FlowRunner
from engine.state import ExecutionState, SQLiteStateStore
from engine.steps.checkpoint import execute_checkpoint
from engine.steps.human_gate import execute_human_gate
from engine.steps.loop import execute_loop
from engine.steps.noop import execute_noop
from engine.steps.parallel import execute_parallel
from engine.steps.subflow import execute_subflow
from engine.steps.transform import execute_transform


def test_loop_items_and_template():
    result = execute_loop({"id": "l", "items": [1, 2, 3], "template": "n={{item}}", "collect_as": "rows"}, {})
    assert result == {"rows": ["n=1", "n=2", "n=3"], "iterations": 3}


def test_loop_exit_condition():
    result = execute_loop({"id": "l", "items": [1, 2, 3], "exit_condition": "item == 2"}, {})
    assert result["loop_results"] == [1]


@pytest.mark.asyncio
async def test_parallel_all_success():
    async def factory(branch, state):
        return {branch['id']: state['x']}
    result = await execute_parallel({"id": "p", "branches": [{"id": "a"}, {"id": "b"}], "join_strategy": "all"}, {"x": 2}, factory)
    assert len(result["parallel_results"]) == 2


@pytest.mark.asyncio
async def test_parallel_n_of_m_failure():
    async def factory(branch, state):
        if branch['id'] == 'a':
            raise RuntimeError('boom')
        return branch['id']
    with pytest.raises(FlowError):
        await execute_parallel({"id": "p", "branches": [{"id": "a"}, {"id": "b"}], "join_strategy": "n_of_m", "required_successes": 2}, {}, factory)


def test_subflow_summary(tmp_path):
    flow = tmp_path / 'child.yaml'
    flow.write_text('''flow:\n  id: child\n  version: "1"\n  steps:\n    - id: pass\n      name: Pass\n      type: noop\n      terminal: true\n''')
    runner = FlowRunner(store=SQLiteStateStore(tmp_path / 'db.sqlite'))
    state = execute_subflow({"id": "sub", "flow_path": str(flow), "output_key": "child"}, runner, {"x": 1})
    assert state["child"]["x"] == 1
    runner.close()


def test_human_gate():
    result = execute_human_gate({"id": "h", "prompt": "Approve", "output_key": "answer"}, {}, lambda prompt: 'yes')
    assert result == {"answer": 'yes'}


def test_checkpoint(tmp_path):
    store = SQLiteStateStore(tmp_path / 'c.sqlite')
    state = ExecutionState(execution_id='e1', flow_id='f', flow_version='1')
    result = execute_checkpoint({"id": "cp", "label": "mid", "metadata": {"a": 1}}, state, store)
    assert result["checkpoint"]["label"] == 'mid'
    assert store.load_checkpoint('e1')["flow_id"] == 'f'
    store.close()


def test_transform_modes():
    assert execute_transform({"id": "t1", "mode": "jinja2", "template": "Hi {{name}}", "output_key": "msg"}, {"name": "Ada"}) == {"msg": "Hi Ada"}
    assert execute_transform({"id": "t2", "mode": "jsonpath", "expression": "$.user.name", "output_key": "name"}, {"user": {"name": "Ada"}}) == {"name": "Ada"}
    assert execute_transform({"id": "t3", "mode": "python_eval", "expression": "x + 2", "output_key": "y"}, {"x": 3}) == {"y": 5}


def test_noop():
    result = execute_noop({"id": "n", "message": "skip"}, {"x": 1})
    assert result["noop"] is True
    assert result["message"] == 'skip'

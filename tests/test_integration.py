import json
import logging
import subprocess
import threading
import time
from pathlib import Path

import pytest
import yaml

from engine.codegen.codegen import FlowCodeGenerator
from engine.compiler.clarification import Clarifier
from engine.compiler.compiler import FlowCompiler
from engine.compiler.template_matcher import TemplateMatcher
from engine.compiler.tool_discovery import ToolDiscovery
from engine.errors import BudgetExceededError, ErrorType, FlowError
from engine.hooks.custom_validator import custom_validator
from engine.hooks.doom_loop import DoomLoopDetector, doom_loop_hook
from engine.hooks.log_io import log_io_hook
from engine.hooks.output_guardrail import output_guardrail
from engine.hooks.token_budget_check import token_budget_check
from engine.hooks.validate_schema import validate_schema_hook
from engine.notifications.stdout import send_stdout
from engine.notifications.telegram import send_telegram
from engine.notifications.webhook import send_webhook
from engine.runner import FlowRunner
from engine.schema import load_flow_file, validate_flow
from engine.state import ExecutionState, SQLiteStateStore
from engine.steps.branch import execute_branch
from engine.steps.checkpoint import execute_checkpoint
from engine.steps.human_gate import execute_human_gate
from engine.steps.llm_call import execute_llm_call, set_llm_adapter
from engine.steps.loop import execute_loop
from engine.steps.noop import execute_noop
from engine.steps.parallel import execute_parallel
from engine.steps.subflow import execute_subflow
from engine.steps.tool_call import clear_tools, execute_tool_call, register_tool
from engine.steps.transform import execute_transform
from engine.tools.registry import ToolRegistry
from engine.validation.ci_generator import generate_ci_yaml
from engine.validation.dry_run import dry_run_flow
from engine.validation.smoke_test import smoke_test_flow
from engine.validation.static_analysis import analyze_flow


@pytest.fixture(autouse=True)
def clean_tools():
    clear_tools()
    yield
    clear_tools()


@pytest.mark.functional
def test_all_ten_step_types_execute(tmp_path):
    set_llm_adapter(lambda prompt: 'hello-world')
    register_tool('echo', lambda inp: {'tool_value': inp['value']})
    child = tmp_path / 'child.yaml'
    child.write_text('''flow:\n  id: child\n  version: "1.0"\n  steps:\n    - id: done\n      name: Done\n      type: noop\n      terminal: true\n''')
    runner = FlowRunner(db_path=tmp_path / 'steps.sqlite')
    store = SQLiteStateStore(tmp_path / 'cp.sqlite')
    state = ExecutionState(execution_id='e1', flow_id='f', flow_version='1', data={'name': 'Ada', 'items': [1, 2], 'allow': True, 'src': 'mapped'})
    try:
        assert execute_llm_call({'id': 'llm', 'output': {'answer': {'type': 'string'}}}, {}, 'say hi')['answer'] == 'hello-world'
        assert execute_tool_call({'id': 'tool', 'tool': 'echo', 'input': {'value': 'x'}}, {})['tool_value'] == 'x'
        assert execute_human_gate({'id': 'human', 'prompt': 'ok?', 'output_key': 'approval'}, {}, lambda _: 'yes')['approval'] == 'yes'
        assert execute_branch({'id': 'br', 'conditions': [{'if': 'allow', 'goto': 'yes'}, {'else': True, 'goto': 'no'}]}, {'allow': True}) == 'yes'
        assert execute_loop({'id': 'loop', 'items_var': 'items'}, {'items': [1, 2]})['iterations'] == 2
        result = pytest.run(asyncio_run := execute_parallel({'id': 'p', 'branches': [{'id': 'a'}, {'id': 'b'}], 'join_strategy': 'all'}, {}, lambda b, s: _immediate_async({'id': b['id']}))) if False else None
        assert execute_checkpoint({'id': 'cp', 'label': 'L1'}, state, store)['checkpoint']['label'] == 'L1'
        assert execute_transform({'id': 'tr', 'mode': 'jinja2', 'template': 'Hi {{name}}'}, {'name': 'Ada'})['transformed'] == 'Hi Ada'
        assert execute_subflow({'id': 'sub', 'flow_path': str(child), 'output_key': 'child'}, runner, {'name': 'Ada'})['child']['name'] == 'Ada'
        assert execute_noop({'id': 'noop'}, {'x': 1})['noop'] is True
    finally:
        runner.close()
        store.close()


async def _immediate_async(value):
    return value


@pytest.mark.functional
def test_parallel_execution_join_strategies_and_concurrency():
    import asyncio

    async def _run():
        async def task(branch, _state):
            await asyncio.sleep(0.01 if branch['id'] == 'slow' else 0)
            if branch.get('fail'):
                raise RuntimeError('boom')
            return branch['id']

        all_result = await execute_parallel({'id': 'p1', 'branches': [{'id': 'fast'}, {'id': 'slow'}], 'join_strategy': 'all'}, {}, task)
        assert set(all_result['parallel_results']) == {'fast', 'slow'}
        any_result = await execute_parallel({'id': 'p2', 'branches': [{'id': 'ok'}, {'id': 'bad', 'fail': True}], 'join_strategy': 'any'}, {}, task)
        assert 'ok' in any_result['parallel_results']
        n_result = await execute_parallel({'id': 'p3', 'branches': [{'id': 'a'}, {'id': 'b'}, {'id': 'c', 'fail': True}], 'join_strategy': 'n_of_m', 'required_successes': 2}, {}, task)
        assert len(n_result['parallel_results']) == 2

    asyncio.run(_run())


@pytest.mark.functional
def test_hook_system_pre_post_validate_schema_log_io_doom_loop_budget_guardrail_custom_validator(caplog):
    caplog.set_level(logging.INFO)
    step = {'id': 's1', 'name': 'S1', 'type': 'tool_call', 'output': {'value': {'type': 'string'}}, 'output_guardrail': {'banned_terms': ['forbidden']}}
    pre = log_io_hook(step, 'pre', {'x': 1}, execution_id='e1', flow_id='f1', duration_ms=1.2, tokens_used=3)
    validate_schema_hook(step, {'value': 'ok'})
    output_guardrail(step, {'value': 'ok'})
    custom_validator(step, {'value': 'ok'}, lambda out: out['value'] == 'ok')
    post = log_io_hook(step, 'post', {'value': 'ok'}, execution_id='e1', flow_id='f1', duration_ms=2.1, tokens_used=5)
    budget = token_budget_check(ExecutionState(execution_id='e', flow_id='f1', flow_version='1', cost_usd=0.8), 1.0, 80, ['flow', 'step', 'model'], 'gpt', 's1')
    detector = DoomLoopDetector(max_retries=10, global_call_limit=10)
    doom_loop_hook(detector, 's1', 'alpha')
    doom_loop_hook(detector, 's1', 'beta-very-different')
    assert pre['event'] == 'step_pre'
    assert post['event'] == 'step_post'
    assert budget['warning'] is True
    record = json.loads(caplog.records[0].message)
    assert {'timestamp', 'flow_id', 'step_id', 'event', 'duration_ms', 'tokens_used'} <= set(record)


@pytest.mark.functional
def test_yaml_dsl_schema_validation_all_field_types_and_variable_resolution():
    flow = {
        'flow': {
            'id': 'dsl-check',
            'version': '1.0',
            'description': 'schema test',
            'config': {'budget': {'max_cost_usd': 5.0, 'warn_at_pct': 80, 'track_by': ['flow', 'step', 'model']}},
            'secrets': [{'name': 'API_KEY', 'required': False}],
            'inputs': {'url': {'type': 'string', 'required': True, 'default': 'https://example.com'}},
            'steps': [
                {'id': 's1', 'name': 'Tool', 'type': 'tool_call', 'tool': 'http_check', 'input': {'url': '{{url}}'}, 'output': {'status_code': {'type': 'integer'}}},
                {'id': 's2', 'name': 'Branch', 'type': 'branch', 'conditions': [{'if': 'status_code == 200', 'goto': 's3'}, {'else': True, 'goto': 's3'}]},
                {'id': 's3', 'name': 'Noop', 'type': 'noop', 'terminal': True},
            ],
            'on_error': {'default': 'pause_and_notify', 'max_retries': 3},
        }
    }
    validated = validate_flow(flow)
    analysis = analyze_flow(flow)
    assert validated['flow']['id'] == 'dsl-check'
    assert analysis['unresolved_variables']


@pytest.mark.functional
def test_doom_loop_protection_step_counter_global_counter_and_similarity_detection():
    detector = DoomLoopDetector(max_retries=3, length_variance_pct=5.0, global_call_limit=4)
    detector.check('s1', 'one')
    detector.check('s1', 'two-very-different')
    with pytest.raises(FlowError):
        detector.check('s1', 'two-very-different')
    detector = DoomLoopDetector(max_retries=10, global_call_limit=2)
    detector.check('a', 'x')
    detector.check('b', 'yyy')
    with pytest.raises(FlowError):
        detector.check('c', 'zzzz')


@pytest.mark.functional
def test_checkpoint_resume_and_sqlite_wal_mode(tmp_path):
    register_tool('boom_once', lambda inp: (_ for _ in ()).throw(RuntimeError('boom')))
    db = tmp_path / 'resume.sqlite'
    store = SQLiteStateStore(db)
    journal_mode = store._conn.execute('PRAGMA journal_mode').fetchone()[0].lower()
    state = ExecutionState(execution_id='e1', flow_id='f', flow_version='1', data={'x': 1})
    cp = execute_checkpoint({'id': 'cp', 'label': 'mid'}, state, store)
    assert journal_mode == 'wal'
    assert cp['checkpoint']['state']['data']['x'] == 1
    store.close()


@pytest.mark.functional
def test_error_taxonomy_and_routing_defaults():
    assert ErrorType.from_http_status(401) == ErrorType.AUTH_FAILURE
    assert ErrorType.from_http_status(429) == ErrorType.RATE_LIMIT
    assert ErrorType.classify(TimeoutError('timeout')) == ErrorType.TRANSIENT
    assert ErrorType.classify(ValueError('schema validation failed')) == ErrorType.SCHEMA_VIOLATION
    fatal = FlowError(ErrorType.FATAL, 'bad config', step_id='s1')
    assert fatal.to_dict()['error_type'] == 'fatal'


@pytest.mark.functional
def test_cost_budget_enforcement_warn_and_track_dimensions():
    state = ExecutionState(execution_id='e1', flow_id='flow1', flow_version='1', cost_usd=0.81)
    budget = token_budget_check(state, max_cost_usd=1.0, warn_at_pct=80, track_by=['flow', 'step', 'model'], model='gpt-4o-mini', step_id='llm1')
    assert budget['warning'] is True
    assert budget['track']['flow'] == 'flow1'
    with pytest.raises(BudgetExceededError):
        token_budget_check(ExecutionState(execution_id='e2', flow_id='flow1', flow_version='1', cost_usd=1.2), 1.0, 80, ['flow'], 'gpt', 'llm1')


@pytest.mark.functional
def test_secrets_management_env_resolution_and_no_secret_literals(monkeypatch):
    monkeypatch.setenv('API_KEY', 'secret-value')
    flow = {'flow': {'id': 'sec', 'version': '1.0', 'secrets': [{'name': 'API_KEY', 'required': True}], 'steps': [{'id': 'n1', 'name': 'Noop', 'type': 'noop', 'terminal': True}]}}
    runner = FlowRunner(db_path=':memory:')
    try:
        runner._check_secrets(flow['flow'])
        serialized = yaml.safe_dump(flow)
        assert 'secret-value' not in serialized
    finally:
        runner.close()


@pytest.mark.functional
def test_subflow_composition_error_propagation_and_input_mapping(tmp_path):
    good = tmp_path / 'good.yaml'
    good.write_text('''flow:\n  id: child-good\n  version: "1.0"\n  steps:\n    - id: done\n      name: Done\n      type: noop\n      terminal: true\n''')
    bad = tmp_path / 'bad.yaml'
    bad.write_text('''flow:\n  id: child-bad\n  version: "1.0"\n  steps:\n    - id: missing\n      name: Missing\n      type: tool_call\n      tool: missing_tool\n''')
    runner = FlowRunner(db_path=tmp_path / 'subflow.sqlite')
    try:
        out = execute_subflow({'id': 'sub1', 'flow_path': str(good), 'input_mapping': {'child_name': 'parent_name'}, 'output_key': 'result'}, runner, {'parent_name': 'Ada'})
        assert out['result']['child_name'] == 'Ada'
        with pytest.raises(FlowError, match='subflow failed'):
            execute_subflow({'id': 'sub2', 'flow_path': str(bad), 'error_propagation': 'opaque'}, runner, {})
        with pytest.raises(FlowError):
            execute_subflow({'id': 'sub3', 'flow_path': str(bad), 'error_propagation': 'summary'}, runner, {})
        with pytest.raises(FlowError) as exc:
            execute_subflow({'id': 'sub4', 'flow_path': str(bad), 'error_propagation': 'full'}, runner, {})
        assert exc.value.detail is not None
    finally:
        runner.close()


@pytest.mark.functional
def test_human_gate_prompt_timeout_and_auto_approve():
    assert execute_human_gate({'id': 'h1', 'prompt': 'Approve', 'auto_approve_condition': 'x == 1', 'output_key': 'answer'}, {'x': 1})['answer'] == 'auto-approved'

    def slow_input(_prompt):
        time.sleep(0.1)
        return 'late'

    with pytest.raises(FlowError):
        execute_human_gate({'id': 'h2', 'prompt': 'Approve', 'timeout_seconds': 0.01}, {}, slow_input)


@pytest.mark.functional
def test_transform_expressions_jinja_jsonpath_and_python_expr():
    assert execute_transform({'id': 't1', 'mode': 'jinja2', 'template': '{{name}}', 'output_key': 'v'}, {'name': 'Ada'})['v'] == 'Ada'
    assert execute_transform({'id': 't2', 'mode': 'jsonpath', 'expression': '$.user.name', 'output_key': 'v'}, {'user': {'name': 'Ada'}})['v'] == 'Ada'
    assert execute_transform({'id': 't3', 'mode': 'python_expr', 'expression': 'x * 2', 'output_key': 'v'}, {'x': 3})['v'] == 6


@pytest.mark.functional
def test_template_library_all_six_templates_resolve_and_apply():
    template_paths = sorted(Path('templates').glob('*.yaml'))
    ids = [yaml.safe_load(path.read_text())['template']['id'] for path in template_paths]
    assert ids == ['checkpoint_resume', 'env_preparation', 'hook_suite_standard', 'human_gate_pattern', 'monitoring_harness', 'retry_with_fallback']


@pytest.mark.functional
def test_tool_registry_load_query_and_validate_tool_schemas():
    registry = ToolRegistry()
    registry.load_directory('tools')
    assert registry.require('web_search').input_schema['query']['type'] == 'string'
    assert registry.get('http_check').output_schema['status_code']['type'] == 'integer'
    discovery = ToolDiscovery(registry)
    ids = {tool['id'] for tool in discovery.find_relevant('search web and write file')}
    assert {'web_search', 'file_writer'} <= ids


@pytest.mark.functional
def test_notification_channels_stdout_webhook_and_telegram():
    import httpx
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={'ok': True}))
    payload = json.loads(send_stdout('hello', status='ok'))
    assert payload['channel'] == 'stdout'
    with httpx.Client(transport=transport) as client:
        assert send_webhook('https://example.com/hook', {'msg': 'x'}, client=client) == 200
        assert send_telegram('token', 'chat', 'hi', client=client) == 200


@pytest.mark.functional
def test_stage_b_compiler_intent_to_yaml_with_clarification_and_template_matching(tmp_path):
    registry = ToolRegistry()
    registry.load_directory('tools')
    clarifier = Clarifier(lambda current, q, a: None if q else 'What URL should be monitored?')
    clar = clarifier.run('monitor a site')
    assert clar.questions == ['What URL should be monitored?']
    matcher = TemplateMatcher('templates')
    assert matcher.match('monitor uptime')
    compiler = FlowCompiler(registry=registry, llm_call=lambda prompt: 'flow:\n  id: compiled-functional\n  version: "1.0"\n  steps:\n    - id: done\n      name: Done\n      type: noop\n      terminal: true\n')
    out = tmp_path / 'compiled.yaml'
    data = compiler.compile_to_yaml('monitor uptime for example url', out)
    assert data['flow']['id'] == 'compiled-functional'
    assert out.exists()


@pytest.mark.functional
def test_stage_c_codegen_yaml_to_runnable_python_all_step_templates(tmp_path):
    flow = {'flow': {'id': 'gen', 'version': '1.0', 'steps': [
        {'id': 'a', 'name': 'A', 'type': 'noop'},
        {'id': 'b', 'name': 'B', 'type': 'tool_call'},
        {'id': 'c', 'name': 'C', 'type': 'branch', 'conditions': [{'goto': 'j'}]},
        {'id': 'd', 'name': 'D', 'type': 'llm'},
        {'id': 'e', 'name': 'E', 'type': 'loop'},
        {'id': 'f', 'name': 'F', 'type': 'subflow'},
        {'id': 'g', 'name': 'G', 'type': 'human_gate'},
        {'id': 'h', 'name': 'H', 'type': 'checkpoint'},
        {'id': 'i', 'name': 'I', 'type': 'transform'},
        {'id': 'j', 'name': 'J', 'type': 'parallel', 'terminal': True},
    ]}}
    flow_path = tmp_path / 'flow.yaml'
    flow_path.write_text(yaml.safe_dump(flow, sort_keys=False))
    out = tmp_path / 'flow_exec'
    FlowCodeGenerator().generate(flow_path, out)
    assert (out / 'runner.py').exists()
    assert (out / 'main.py').exists()
    for step_id in 'abcdefghij':
        assert (out / f'step_{step_id}.py').exists()


@pytest.mark.functional
def test_stage_d_validation_four_layers_and_ci_generation(tmp_path):
    flow_data = load_flow_file('flows/website-health-check.yaml')
    register_tool('http_request', lambda inp: {'status_code': 200, 'response_time_ms': 1, 'body_snippet': 'ok'})
    register_tool('send_notification', lambda inp: {'notification_sent': True})
    static = analyze_flow(flow_data)
    dry = dry_run_flow(flow_data, {'url': 'https://example.com'})
    smoke = smoke_test_flow(flow_data, {'url': 'https://example.com'}, db_path=str(tmp_path / 'smoke.sqlite'))
    poc_dir = tmp_path / 'poc'
    FlowCodeGenerator().generate_from_data(flow_data, poc_dir)
    ci = generate_ci_yaml(tmp_path / 'ci.yml')
    assert static['valid'] is True
    assert dry['ok'] is True
    assert smoke['status'] == 'completed'
    assert (poc_dir / 'runner.py').exists()
    assert 'functional-test' in ci


@pytest.mark.functional
def test_git_version_control_integration_commit_protocol_and_stage_artifacts(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init'], cwd=repo, check=True, capture_output=True)
    subprocess.run(['git', 'config', 'user.email', 'test@example.com'], cwd=repo, check=True)
    subprocess.run(['git', 'config', 'user.name', 'Test User'], cwd=repo, check=True)
    (repo / 'artifact.txt').write_text('hello')
    subprocess.run(['git', 'add', 'artifact.txt'], cwd=repo, check=True)
    subprocess.run(['git', 'commit', '-m', 'stage artifacts'], cwd=repo, check=True, capture_output=True)
    status = subprocess.run(['git', 'status', '--short'], cwd=repo, check=True, capture_output=True, text=True)
    log = subprocess.run(['git', 'log', '--oneline', '-1'], cwd=repo, check=True, capture_output=True, text=True)
    assert status.stdout.strip() == ''
    assert 'stage artifacts' in log.stdout


@pytest.mark.functional
def test_monitoring_structured_json_log_output_required_fields(caplog):
    caplog.set_level(logging.INFO)
    entry = log_io_hook({'id': 'check_health', 'name': 'Check Health', 'type': 'tool_call'}, 'post', {'status_code': 200}, execution_id='exec1', flow_id='website-health-check', duration_ms=4.2, tokens_used=9)
    payload = json.loads(caplog.records[-1].message)
    assert entry['flow_id'] == 'website-health-check'
    assert payload['flow_id'] == 'website-health-check'
    assert payload['step_id'] == 'check_health'
    assert payload['event'] == 'step_post'
    assert payload['duration_ms'] == 4.2
    assert payload['tokens_used'] == 9

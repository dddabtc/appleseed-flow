from pathlib import Path

from engine.compiler.clarification import Clarifier
from engine.compiler.compiler import FlowCompiler
from engine.compiler.template_matcher import TemplateMatcher
from engine.compiler.tool_discovery import ToolDiscovery
from engine.tools.registry import ToolRegistry


def test_clarifier_stops_when_done():
    clarifier = Clarifier(lambda current, q, a: None)
    result = clarifier.run('monitor site')
    assert result.complete is True
    assert result.rounds == 0


def test_template_matcher():
    matcher = TemplateMatcher('templates')
    matches = matcher.match('monitor uptime health checks')
    assert matches
    assert matches[0]['id'] == 'monitoring_harness'


def test_tool_discovery():
    registry = ToolRegistry()
    registry.load_directory('tools')
    discovery = ToolDiscovery(registry)
    tools = discovery.find_relevant('search the web and write a file')
    ids = {tool['id'] for tool in tools}
    assert 'web_search' in ids
    assert 'file_writer' in ids


def test_compiler_with_mock_llm(tmp_path):
    registry = ToolRegistry()
    registry.load_directory('tools')
    compiler = FlowCompiler(
        registry=registry,
        llm_call=lambda prompt: 'flow:\n  id: compiled-test\n  version: "1.0"\n  steps:\n    - id: done\n      name: Done\n      type: noop\n      terminal: true\n'
    )
    data = compiler.compile_intent('monitor example url')
    assert data['flow']['id'] == 'compiled-test'
    out = tmp_path / 'flow.yaml'
    compiler.compile_to_yaml('monitor example url', out)
    assert 'compiled-test' in out.read_text()

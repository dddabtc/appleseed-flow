from engine.tools.registry import ToolRegistry


def test_load_directory():
    registry = ToolRegistry()
    loaded = registry.load_directory('tools')
    assert len(loaded) >= 3
    assert registry.get('web_search').name == 'Web Search'


def test_require_and_search():
    registry = ToolRegistry()
    registry.load_directory('tools')
    assert registry.require('http_check').id == 'http_check'
    matches = registry.search('write')
    assert any(tool.id == 'file_writer' for tool in matches)

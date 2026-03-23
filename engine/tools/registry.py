"""YAML-backed tool registry."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class ToolDefinition:
    id: str
    name: str
    description: str = ""
    input_schema: dict[str, Any] | None = None
    output_schema: dict[str, Any] | None = None
    config: dict[str, Any] | None = None
    source_path: str | None = None


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def load_file(self, path: str | Path) -> ToolDefinition:
        data = yaml.safe_load(Path(path).read_text())
        tool = self._parse(data, str(path))
        self._tools[tool.id] = tool
        return tool

    def load_directory(self, path: str | Path) -> list[ToolDefinition]:
        loaded = []
        for file_path in sorted(Path(path).glob('*.yaml')):
            loaded.append(self.load_file(file_path))
        return loaded

    def get(self, tool_id: str) -> ToolDefinition | None:
        return self._tools.get(tool_id)

    def require(self, tool_id: str) -> ToolDefinition:
        tool = self.get(tool_id)
        if tool is None:
            raise KeyError(f"Tool '{tool_id}' not found")
        return tool

    def list_ids(self) -> list[str]:
        return sorted(self._tools)

    def search(self, text: str) -> list[ToolDefinition]:
        needle = text.lower()
        return [tool for tool in self._tools.values() if needle in tool.id.lower() or needle in tool.name.lower() or needle in tool.description.lower()]

    def _parse(self, data: dict[str, Any], source_path: str) -> ToolDefinition:
        if 'tool' in data:
            data = data['tool']
        return ToolDefinition(
            id=data['id'],
            name=data.get('name', data['id']),
            description=data.get('description', ''),
            input_schema=data.get('input_schema', {}),
            output_schema=data.get('output_schema', {}),
            config=data.get('config', {}),
            source_path=source_path,
        )

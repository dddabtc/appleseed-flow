"""Shared tool registry and YAML-backed tool definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml


ToolFunction = Callable[[dict[str, Any]], dict[str, Any]]


@dataclass
class ToolDefinition:
    """Structured tool definition used by Stage B discovery."""

    id: str
    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    examples: list[dict[str, Any]] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    source_path: str | None = None
    handler: ToolFunction | None = None

    def summary(self) -> dict[str, str]:
        return {"id": self.id, "name": self.name, "description": self.description}


class ToolRegistry:
    """In-memory registry for tool handlers and metadata."""

    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}

    def register(self, name: str, func: ToolFunction, definition: ToolDefinition | None = None) -> None:
        current = definition or self._definitions.get(name) or ToolDefinition(id=name, name=name)
        current.handler = func
        self._definitions[current.id] = current

    def register_definition(self, definition: ToolDefinition) -> None:
        current = self._definitions.get(definition.id)
        if current and current.handler and not definition.handler:
            definition.handler = current.handler
        self._definitions[definition.id] = definition

    def load_file(self, path: str | Path) -> ToolDefinition:
        with Path(path).open() as handle:
            data = yaml.safe_load(handle) or {}
        definition = _parse_definition(data, str(path))
        self.register_definition(definition)
        return definition

    def load_directory(self, path: str | Path) -> list[ToolDefinition]:
        return [self.load_file(file_path) for file_path in sorted(Path(path).glob("*.yaml"))]

    def unregister(self, name: str) -> None:
        self._definitions.pop(name, None)

    def get(self, tool_id: str) -> ToolDefinition | None:
        return self._definitions.get(tool_id)

    def get_tool(self, name: str) -> ToolFunction | None:
        definition = self._definitions.get(name)
        return definition.handler if definition else None

    def get_definition(self, name: str) -> ToolDefinition | None:
        return self._definitions.get(name)

    def require(self, tool_id: str) -> ToolDefinition:
        tool = self.get(tool_id)
        if tool is None:
            raise KeyError(f"Tool '{tool_id}' not found")
        return tool

    def list_tools(self) -> list[str]:
        return sorted(self._definitions.keys())

    def list_ids(self) -> list[str]:
        return self.list_tools()

    def list_summaries(self) -> list[dict[str, str]]:
        return [self._definitions[name].summary() for name in self.list_tools()]

    def search(self, text: str) -> list[ToolDefinition]:
        needle = text.lower()
        return [
            definition
            for definition in self._definitions.values()
            if needle in definition.id.lower()
            or needle in definition.name.lower()
            or needle in definition.description.lower()
        ]

    def search_tools(self, capability: str) -> list[dict[str, str]]:
        return [definition.summary() for definition in self.search(capability)]

    def clear(self) -> None:
        self._definitions.clear()


_REGISTRY = ToolRegistry()


def register_tool(name: str, func: ToolFunction, definition: ToolDefinition | None = None) -> None:
    _REGISTRY.register(name, func, definition)


def unregister_tool(name: str) -> None:
    _REGISTRY.unregister(name)


def get_tool(name: str) -> ToolFunction | None:
    return _REGISTRY.get_tool(name)


def get_tool_definition(name: str) -> ToolDefinition | None:
    return _REGISTRY.get_definition(name)


def list_tools() -> list[str]:
    return _REGISTRY.list_tools()


def search_tools(capability: str) -> list[dict[str, str]]:
    return _REGISTRY.search_tools(capability)


def clear_tools() -> None:
    _REGISTRY.clear()


def load_tool_definitions(path: str | Path) -> list[ToolDefinition]:
    """Load one or more YAML tool definitions from disk."""

    path = Path(path)
    paths = sorted(path.glob("*.yaml")) if path.is_dir() else [path]
    definitions: list[ToolDefinition] = []
    for tool_path in paths:
        definition = _REGISTRY.load_file(tool_path)
        definitions.append(definition)
    return definitions


def _parse_definition(data: dict[str, Any], source_path: str) -> ToolDefinition:
    tool = data.get("tool", data)
    name = tool.get("name") or tool["id"]
    return ToolDefinition(
        id=tool.get("id") or name,
        name=name,
        description=tool.get("description", ""),
        input_schema=tool.get("input_schema", {}),
        output_schema=tool.get("output_schema", {}),
        examples=tool.get("examples", []),
        config=tool.get("config", {}),
        source_path=source_path,
    )

"""Tool discovery from the YAML registry."""

from __future__ import annotations

from engine.tools.registry import ToolRegistry


class ToolDiscovery:
    def __init__(self, registry: ToolRegistry):
        self.registry = registry

    def find_relevant(self, intent: str, limit: int = 5) -> list[dict]:
        terms = [term for term in intent.lower().replace('-', ' ').split() if len(term) > 2]
        found = {}
        for term in terms:
            for tool in self.registry.search(term):
                found[tool.id] = {
                    'id': tool.id,
                    'name': tool.name,
                    'description': tool.description,
                }
        return list(found.values())[:limit]

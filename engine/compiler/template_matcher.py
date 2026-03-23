"""Intent to template matcher using token overlap."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class TemplateMatcher:
    def __init__(self, template_dir: str | Path = 'templates'):
        self.template_dir = Path(template_dir)
        self.templates = self._load()

    def _load(self) -> list[dict[str, Any]]:
        results = []
        for path in sorted(self.template_dir.glob('*.yaml')):
            data = yaml.safe_load(path.read_text())['template']
            data['_path'] = str(path)
            results.append(data)
        return results

    def match(self, intent: str, limit: int = 3) -> list[dict[str, Any]]:
        tokens = set(intent.lower().replace('-', ' ').split())
        scored = []
        for template in self.templates:
            keywords = set(template.get('intent_keywords', []))
            score = len(tokens & keywords)
            if score:
                scored.append((score, template))
        scored.sort(key=lambda item: (-item[0], item[1]['id']))
        return [template for _, template in scored[:limit]]

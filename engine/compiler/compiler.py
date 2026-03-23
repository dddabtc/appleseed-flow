"""Stage B compiler: intent -> flow YAML."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

import yaml

from engine.compiler.clarification import Clarifier
from engine.compiler.template_matcher import TemplateMatcher
from engine.compiler.tool_discovery import ToolDiscovery
from engine.tools.registry import ToolRegistry

try:
    import litellm  # type: ignore
except Exception:  # pragma: no cover
    litellm = None


class FlowCompiler:
    def __init__(
        self,
        registry: ToolRegistry | None = None,
        matcher: TemplateMatcher | None = None,
        llm_call: Callable[[str], str] | None = None,
        template_dir: str | Path = 'templates',
    ) -> None:
        self.registry = registry or ToolRegistry()
        if not self.registry.list_ids() and Path('tools').exists():
            self.registry.load_directory('tools')
        self.matcher = matcher or TemplateMatcher(template_dir)
        self.discovery = ToolDiscovery(self.registry)
        self.clarifier = Clarifier(self._next_question)
        self.llm_call = llm_call or self._default_llm_call

    def compile_intent(self, intent: str) -> dict[str, Any]:
        clarified = self.clarifier.run(intent)
        matched = self.matcher.match(clarified.clarified_intent)
        tools = self.discovery.find_relevant(clarified.clarified_intent)
        prompt = self._build_prompt(clarified.clarified_intent, matched, tools)
        yaml_text = self.llm_call(prompt)
        data = yaml.safe_load(yaml_text)
        if 'flow' not in data:
            raise ValueError('LLM did not return flow YAML')
        return data

    def compile_to_yaml(self, intent: str, output_path: str | Path) -> dict[str, Any]:
        data = self.compile_intent(intent)
        Path(output_path).write_text(yaml.safe_dump(data, sort_keys=False))
        return data

    def _next_question(self, current: str, questions: list[str], answers: list[str]) -> str | None:
        lowered = current.lower()
        if 'monitor' in lowered and 'url' not in lowered and not questions:
            return 'What URL should be monitored?'
        return None

    def _build_prompt(self, intent: str, templates: list[dict[str, Any]], tools: list[dict[str, Any]]) -> str:
        return yaml.safe_dump({
            'task': 'generate_flow_yaml',
            'intent': intent,
            'templates': [t['id'] for t in templates],
            'tools': tools,
        }, sort_keys=False)

    def _default_llm_call(self, prompt: str) -> str:
        if litellm is not None and os.environ.get('OPENAI_API_KEY'):
            response = litellm.completion(model='gpt-4o-mini', messages=[{'role': 'user', 'content': prompt}])
            return response['choices'][0]['message']['content']
        return yaml.safe_dump({
            'flow': {
                'id': 'compiled-flow',
                'version': '1.0',
                'description': 'Mock-compiled flow',
                'steps': [{'id': 'noop_step', 'name': 'Noop', 'type': 'noop', 'terminal': True}],
            }
        }, sort_keys=False)

"""Stage C codegen: flow.yaml -> runnable Python package."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader


class FlowCodeGenerator:
    def __init__(self, template_dir: str | Path | None = None) -> None:
        self.template_dir = Path(template_dir or Path(__file__).with_name('templates'))
        self.env = Environment(loader=FileSystemLoader(str(self.template_dir)), autoescape=False, keep_trailing_newline=True)

    def generate(self, flow_path: str | Path, output_dir: str | Path) -> Path:
        data = yaml.safe_load(Path(flow_path).read_text())
        return self.generate_from_data(data, output_dir)

    def generate_from_data(self, flow_data: dict[str, Any], output_dir: str | Path) -> Path:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        flow = flow_data['flow']
        context = {'flow': flow, 'steps': flow.get('steps', [])}

        for step in flow.get('steps', []):
            step_type = step['type']
            template_name = f'{step_type}.py.j2'
            target_name = f"step_{step['id']}.py"
            self._render(template_name, out / target_name, {'step': step, 'step_repr': repr(step), **context})

        self._render('runner.py.j2', out / 'runner.py', context)
        self._render('main.py.j2', out / 'main.py', context)
        (out / '__init__.py').write_text('')
        return out

    def _render(self, template_name: str, target_path: Path, context: dict[str, Any]) -> None:
        template = self.env.get_template(template_name)
        target_path.write_text(template.render(**context))

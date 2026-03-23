import importlib.util
from pathlib import Path

from engine.codegen.codegen import FlowCodeGenerator


def test_codegen_generates_runnable_files(tmp_path):
    flow = tmp_path / 'flow.yaml'
    flow.write_text('''flow:\n  id: sample\n  version: "1.0"\n  steps:\n    - id: done\n      name: Done\n      type: noop\n      terminal: true\n''')
    out = tmp_path / 'flow_exec'
    gen = FlowCodeGenerator()
    gen.generate(flow, out)
    assert (out / 'runner.py').exists()
    assert (out / 'main.py').exists()
    step_module = out / 'step_done.py'
    assert step_module.exists()

    spec = importlib.util.spec_from_file_location('step_done', step_module)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    result = module.run_step({'x': 1})
    assert result['step_id'] == 'done'

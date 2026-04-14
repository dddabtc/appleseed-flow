"""SOPBench integration for Appleseed Flow.

Modules:
    loader      - Parse SOPBench task JSON files
    compiler    - Convert directed_action_graph to appleseed-flow YAML
    bank_tools  - Mock bank domain tool implementations
"""

from engine.sopbench.loader import load_bank_tasks, get_all_tool_names, flatten_tasks
from engine.sopbench.compiler import compile_task_to_flow, compile_agent_loop
from engine.sopbench.bank_tools import register_bank_tools

__all__ = [
    "load_bank_tasks",
    "get_all_tool_names",
    "flatten_tasks",
    "compile_task_to_flow",
    "compile_agent_loop",
    "register_bank_tools",
]

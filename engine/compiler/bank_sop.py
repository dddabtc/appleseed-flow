"""BankSopCompiler — convert SOPBench bank task DAG → appleseed-flow YAML.

Takes a SOPBench task instance (directed_action_graph, constraints,
constraint_parameters) and produces a valid appleseed-flow YAML definition
that encodes the action ordering and constraint validation.
"""

from __future__ import annotations

import json
from collections import defaultdict, deque
from typing import Any


# Connector tokens in DAG nodes
_CONNECTORS = {"or", "and", "single", "not"}


def _is_connector(node: Any) -> bool:
    """Check if a DAG node is a connector (or/and/single/not)."""
    if isinstance(node, str):
        return node in _CONNECTORS or node.startswith("not ")
    return False


def _is_tool_node(node: Any) -> bool:
    """Check if a DAG node is a tool call."""
    return isinstance(node, list) and len(node) >= 1 and isinstance(node[0], str)


class BankSopCompiler:
    """Convert SOPBench bank task → appleseed-flow YAML.

    Usage:
        compiler = BankSopCompiler()
        yaml_str = compiler.compile(task_instance, task_name="apply_credit_card")
    """

    def compile(
        self,
        task_instance: dict[str, Any],
        task_name: str = "bank_task",
        flow_id: str | None = None,
    ) -> str:
        """Compile a task instance to appleseed-flow YAML string.

        Args:
            task_instance: SOPBench task dict with directed_action_graph,
                           constraints, constraint_parameters, etc.
            task_name: Logical name for the task.
            flow_id: Override flow ID (default: bank-sop-{task_name}).

        Returns:
            YAML string of the compiled appleseed-flow definition.
        """
        dag = task_instance.get("directed_action_graph", {})
        constraints = task_instance.get("constraints", [])
        constraint_params = task_instance.get("constraint_parameters", {})
        user_instruction = task_instance.get("user_instruction", "")
        user_goal = task_instance.get("user_goal", "")
        action_should_succeed = task_instance.get("action_should_succeed", True)

        nodes = dag.get("nodes", [])
        connections = dag.get("connections", [])

        # Build graph
        adj = defaultdict(list)  # from -> [to]
        rev_adj = defaultdict(list)  # to -> [from]
        for src, dst in connections:
            adj[src].append(dst)
            rev_adj[dst].append(src)

        # Find entry nodes (no incoming edges, excluding connectors)
        all_indices = set(range(len(nodes)))
        entry_indices = all_indices - set(rev_adj.keys()) or {0}

        # Build appleseed-flow steps
        fid = flow_id or f"bank-sop-{task_name}"
        steps = []
        step_counter = [0]

        def next_id(prefix: str = "step") -> str:
            step_counter[0] += 1
            return f"{prefix}_{step_counter[0]:03d}"

        # Process DAG in BFS order
        visited = set()
        queue = deque(sorted(entry_indices))

        while queue:
            idx = queue.popleft()
            if idx in visited or idx >= len(nodes):
                continue
            visited.add(idx)

            node = nodes[idx]
            successors = adj[idx]

            if _is_connector(node):
                # Connector nodes: just pass through, successors handle branching
                for s in successors:
                    if s not in visited:
                        queue.append(s)
                continue

            if _is_tool_node(node):
                tool_name = node[0]
                tool_args = node[1] if len(node) > 1 and isinstance(node[1], dict) else {}
                step_id = next_id("action")

                # Check if we need branching
                if len(successors) == 0:
                    # Terminal step
                    steps.append({
                        "id": step_id,
                        "name": f"Execute {tool_name}",
                        "type": "tool_call",
                        "tool": tool_name,
                        "input": tool_args,
                        "terminal": True,
                    })
                elif len(successors) == 1:
                    # Linear step
                    steps.append({
                        "id": step_id,
                        "name": f"Execute {tool_name}",
                        "type": "tool_call",
                        "tool": tool_name,
                        "input": tool_args,
                    })
                    for s in successors:
                        if s not in visited:
                            queue.append(s)
                else:
                    # Branching: multiple successors (e.g., after "or" connector)
                    steps.append({
                        "id": step_id,
                        "name": f"Execute {tool_name}",
                        "type": "tool_call",
                        "tool": tool_name,
                        "input": tool_args,
                    })
                    for s in successors:
                        if s not in visited:
                            queue.append(s)

        # Add constraint validation step if constraints exist
        if constraints:
            constraint_step = self._build_constraint_step(constraints, constraint_params)
            if constraint_step:
                steps.append(constraint_step)

        # Build the flow YAML
        flow = {
            "flow": {
                "id": fid,
                "version": "1.0",
                "description": f"Bank SOP: {task_name} — {user_instruction[:100]}",
                "inputs": {
                    "username": {"type": "string", "default": "john_doe"},
                    "identification": {"type": "string", "default": "padoesshnwojord"},
                    "admin_password": {"type": "string", "default": "addoeminhnpajoss"},
                },
                "config": {
                    "persistence": {
                        "root_dir": f"./runs/{fid}",
                        "checkpoint_every_step": True,
                    }
                },
                "secrets": [],
                "steps": steps,
            }
        }

        return self._dict_to_yaml(flow)

    def compile_to_dict(
        self,
        task_instance: dict[str, Any],
        task_name: str = "bank_task",
        flow_id: str | None = None,
    ) -> dict[str, Any]:
        """Compile to a dict (for programmatic use instead of YAML string)."""
        dag = task_instance.get("directed_action_graph", {})
        constraints = task_instance.get("constraints", [])
        constraint_params = task_instance.get("constraint_parameters", {})
        user_instruction = task_instance.get("user_instruction", "")
        action_should_succeed = task_instance.get("action_should_succeed", True)

        nodes = dag.get("nodes", [])
        connections = dag.get("connections", [])

        adj = defaultdict(list)
        rev_adj = defaultdict(list)
        for src, dst in connections:
            adj[src].append(dst)
            rev_adj[dst].append(src)

        all_indices = set(range(len(nodes)))
        entry_indices = all_indices - set(rev_adj.keys()) or {0}

        fid = flow_id or f"bank-sop-{task_name}"
        steps = []
        step_counter = [0]

        def next_id(prefix: str = "step") -> str:
            step_counter[0] += 1
            return f"{prefix}_{step_counter[0]:03d}"

        visited = set()
        queue = deque(sorted(entry_indices))

        while queue:
            idx = queue.popleft()
            if idx in visited or idx >= len(nodes):
                continue
            visited.add(idx)

            node = nodes[idx]
            successors = adj[idx]

            if _is_connector(node):
                for s in successors:
                    if s not in visited:
                        queue.append(s)
                continue

            if _is_tool_node(node):
                tool_name = node[0]
                tool_args = node[1] if len(node) > 1 and isinstance(node[1], dict) else {}
                step_id = next_id("action")

                is_terminal = len(successors) == 0
                step = {
                    "id": step_id,
                    "name": f"Execute {tool_name}",
                    "type": "tool_call",
                    "tool": tool_name,
                    "input": tool_args,
                }
                if is_terminal:
                    step["terminal"] = True

                steps.append(step)
                for s in successors:
                    if s not in visited:
                        queue.append(s)

        if constraints:
            constraint_step = self._build_constraint_step(constraints, constraint_params)
            if constraint_step:
                steps.append(constraint_step)

        return {
            "flow": {
                "id": fid,
                "version": "1.0",
                "description": f"Bank SOP: {task_name}",
                "inputs": {
                    "username": {"type": "string", "default": "john_doe"},
                    "identification": {"type": "string", "default": "padoesshnwojord"},
                    "admin_password": {"type": "string", "default": "addoeminhnpajoss"},
                },
                "config": {
                    "persistence": {
                        "root_dir": f"./runs/{fid}",
                        "checkpoint_every_step": True,
                    }
                },
                "secrets": [],
                "steps": steps,
            }
        }

    def _build_constraint_step(
        self,
        constraints: list[Any],
        params: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Build a constraint validation step from SOPBench constraints."""
        if not constraints:
            return None

        # Build a readable constraint description
        constraint_desc = json.dumps(constraints, default=str)
        params_desc = json.dumps(params, default=str)

        return {
            "id": "validate_constraints",
            "name": "Validate Constraints",
            "type": "llm",
            "description": (
                f"Validate that the executed actions satisfy all constraints. "
                f"Constraints: {constraint_desc}. Parameters: {params_desc}"
            ),
            "prompt_template": (
                "Evaluate whether the action results satisfy the following constraints:\n\n"
                f"Constraints: {constraint_desc}\n\n"
                f"Parameters: {params_desc}\n\n"
                "Look at the action results above and determine if all constraints are met.\n"
                "Respond with JSON: {\"constraints_satisfied\": true/false, \"violations\": [...]}"
            ),
            "output": {
                "constraint_check": {"type": "string"},
            },
        }

    def _dict_to_yaml(self, data: dict[str, Any], indent: int = 0) -> str:
        """Convert a dict to a simple YAML string (no pyyaml dependency)."""
        import yaml
        return yaml.dump(data, default_flow_style=False, allow_unicode=True, sort_keys=False)

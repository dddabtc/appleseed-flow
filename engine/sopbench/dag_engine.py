from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


LOGIC_NODES = {"and", "or"}
SKIP_NODES = LOGIC_NODES | {"single", "chain", "gate"}


@dataclass
class StepPlanEntry:
    tool: str
    required: bool
    depends_on: list[str]
    params: dict[str, Any]


@dataclass
class StepPlan:
    target_tool: str
    steps: list[StepPlanEntry]
    immediate_prerequisites: dict[str, list[str]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_tool": self.target_tool,
            "steps": [asdict(step) for step in self.steps],
            "immediate_prerequisites": self.immediate_prerequisites,
        }


def parse_dag(task_or_dag: dict[str, Any]) -> StepPlan:
    """Parse a SOPBench DAG into prompt/runtime-friendly structures.

    Returns a representative ordered step sequence for prompt guidance and a
    lightweight immediate-prerequisite map for runtime ordering checks.

    Runtime semantics are intentionally conservative:
    - AND children are treated as ordering requirements.
    - OR children are treated as optional branches.
    - We do not force the model to call every prerequisite in the DAG.
    """
    dag = task_or_dag.get("directed_action_graph", task_or_dag)
    nodes = dag.get("nodes", []) or []
    connections = dag.get("connections", []) or []

    if not nodes:
        return StepPlan(target_tool="", steps=[], immediate_prerequisites={})

    children = _children_map(connections)
    target_tool = _tool_name(nodes[0]) or ""
    steps = _build_guidance_steps(nodes, children)
    immediate_prerequisites = _build_immediate_prerequisites(nodes, children)

    return StepPlan(
        target_tool=target_tool,
        steps=steps,
        immediate_prerequisites=immediate_prerequisites,
    )


def format_step_guidance(plan: StepPlan) -> str:
    if not plan.steps:
        return ""

    lines = [f"To complete {plan.target_tool or 'this task'}, follow this order:"]
    for idx, step in enumerate(plan.steps, start=1):
        params = ", ".join(step.params.keys()) if step.params else "no arguments"
        required_label = "required" if step.required else "optional branch"
        deps = f" after {', '.join(step.depends_on)}" if step.depends_on else ""
        lines.append(f"{idx}. {step.tool} ({required_label}; params: {params}){deps}")
    lines.append(
        "Respect this order when you choose to use a tool. Optional OR-branch steps can be skipped entirely."
    )
    return "\n".join(lines)


def validate_tool_order(
    plan: StepPlan | dict[str, Any] | None,
    attempted_tool: str,
    called_tools: list[str],
) -> dict[str, Any] | None:
    """Return a correction payload if attempted_tool is out of order.

    We only enforce immediate mandatory predecessors for non-target tools.
    This avoids over-constraining target actions while still catching concrete
    ordering mistakes like authenticate_admin_password before login_user.
    """
    if not attempted_tool or plan is None:
        return None

    if isinstance(plan, dict):
        target_tool = plan.get("target_tool", "")
        prereq_map = plan.get("immediate_prerequisites", {}) or {}
    else:
        target_tool = plan.target_tool
        prereq_map = plan.immediate_prerequisites

    if attempted_tool == target_tool:
        return None

    required_before = prereq_map.get(attempted_tool, []) or []
    missing = [tool for tool in required_before if tool not in called_tools]
    if not missing:
        return None

    first_missing = missing[0]
    return {
        "tool": attempted_tool,
        "missing": missing,
        "message": (
            f"You cannot call {attempted_tool} yet. "
            f"You need to call {first_missing} before {attempted_tool}."
        ),
    }


def _children_map(connections: list[list[int]]) -> dict[int, list[int]]:
    children: dict[int, list[int]] = {}
    for src, dst in connections:
        children.setdefault(src, []).append(dst)
    return children


def _tool_name(node: Any) -> str | None:
    if isinstance(node, list) and node and isinstance(node[0], str):
        return node[0]
    return None


def _tool_params(node: Any) -> dict[str, Any]:
    if isinstance(node, list) and len(node) > 1 and isinstance(node[1], dict):
        return node[1]
    return {}


def _build_guidance_steps(nodes: list[Any], children: dict[int, list[int]]) -> list[StepPlanEntry]:
    emitted: set[str] = set()
    steps: list[StepPlanEntry] = []

    def walk(node_idx: int, optional: bool = False) -> list[str]:
        if node_idx >= len(nodes):
            return []
        node = nodes[node_idx]

        if isinstance(node, str):
            if node == "or":
                branch_children = children.get(node_idx, [])
                if not branch_children:
                    return []
                return walk(branch_children[0], optional=True)
            if node == "and":
                deps: list[str] = []
                for child_idx in children.get(node_idx, []):
                    for dep in walk(child_idx, optional=optional):
                        if dep not in deps:
                            deps.append(dep)
                return deps
            return []

        tool = _tool_name(node)
        if not tool:
            return []

        deps: list[str] = []
        for child_idx in children.get(node_idx, []):
            child_node = nodes[child_idx] if child_idx < len(nodes) else None
            if child_node == "or":
                for dep in walk(child_idx, optional=True):
                    if dep not in deps:
                        deps.append(dep)
            else:
                for dep in walk(child_idx, optional=optional):
                    if dep not in deps:
                        deps.append(dep)

        if tool not in emitted:
            steps.append(
                StepPlanEntry(
                    tool=tool,
                    required=not optional,
                    depends_on=list(deps),
                    params=_tool_params(node),
                )
            )
            emitted.add(tool)
        return deps + [tool]

    walk(0, optional=False)
    return steps


def _build_immediate_prerequisites(nodes: list[Any], children: dict[int, list[int]]) -> dict[str, list[str]]:
    prereq_map: dict[str, list[str]] = {}

    def mandatory_frontier(node_idx: int) -> list[str]:
        if node_idx >= len(nodes):
            return []
        node = nodes[node_idx]

        if isinstance(node, str):
            if node == "or":
                return []
            if node == "and":
                acc: list[str] = []
                for child_idx in children.get(node_idx, []):
                    for tool in mandatory_frontier(child_idx):
                        if tool not in acc:
                            acc.append(tool)
                return acc
            return []

        tool = _tool_name(node)
        if not tool:
            return []
        return [tool]

    for idx, node in enumerate(nodes):
        tool = _tool_name(node)
        if not tool:
            continue
        acc: list[str] = []
        for child_idx in children.get(idx, []):
            for dep in mandatory_frontier(child_idx):
                if dep not in acc:
                    acc.append(dep)
        prereq_map[tool] = acc

    return prereq_map

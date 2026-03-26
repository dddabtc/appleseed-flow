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


def check_dirgraph_prerequisites(
    dag: dict[str, Any] | None,
    tool_name: str,
    called_tools: list[str],
) -> tuple[bool, str]:
    """Check if all prerequisites for tool_name are satisfied by called_tools.

    Mirrors SOPBench's dfscheck_called_functions logic:
    - AND node: ALL children must be satisfied
    - OR  node: AT LEAST ONE child must be satisfied

    Returns (ok: bool, missing_msg: str).  If dag is None or empty, returns (True, "").
    """
    if not dag or not tool_name:
        return True, ""

    dag_body = dag.get("directed_action_graph", dag)
    nodes = dag_body.get("nodes", []) or []
    connections = dag_body.get("connections", []) or []

    if not nodes:
        return True, ""

    children = _children_map(connections)

    # Build inverse node name map (index → name/type)
    inv_nodes: dict[int, Any] = {}
    for i, node in enumerate(nodes):
        inv_nodes[i] = node

    # Find the index of tool_name in nodes
    target_idx: int | None = None
    for i, node in enumerate(nodes):
        if _tool_name(node) == tool_name:
            target_idx = i
            break

    if target_idx is None:
        # tool not in DAG — no constraint
        return True, ""

    called_set = set(called_tools)

    def dfs_check(node_idx: int) -> tuple[bool, list[str]]:
        """Returns (satisfied, list_of_missing_tools)."""
        if node_idx not in inv_nodes or node_idx >= len(nodes):
            return True, []

        node = nodes[node_idx]

        if isinstance(node, str):
            node_type = node.lower()
            if node_type == "and":
                # ALL children must be satisfied
                missing: list[str] = []
                for child_idx in children.get(node_idx, []):
                    ok, child_missing = dfs_check(child_idx)
                    if not ok:
                        missing.extend(child_missing)
                return (len(missing) == 0), missing

            elif node_type == "or":
                # AT LEAST ONE child must be satisfied
                all_missing: list[str] = []
                child_indices = children.get(node_idx, [])
                for child_idx in child_indices:
                    ok, child_missing = dfs_check(child_idx)
                    if ok:
                        return True, []
                    all_missing.extend(child_missing)
                # None satisfied — collect leaf tools from all branches
                leaf_tools = _collect_leaf_tools(node_idx, nodes, children)
                return False, leaf_tools

            else:
                # Other logic nodes — skip/transparent
                missing = []
                for child_idx in children.get(node_idx, []):
                    ok, child_missing = dfs_check(child_idx)
                    if not ok:
                        missing.extend(child_missing)
                return (len(missing) == 0), missing

        # It's a tool node
        tool = _tool_name(node)
        if not tool:
            return True, []

        if tool == tool_name:
            # This is the target node — check its children (prerequisites)
            missing = []
            for child_idx in children.get(node_idx, []):
                ok, child_missing = dfs_check(child_idx)
                if not ok:
                    missing.extend(child_missing)
            return (len(missing) == 0), missing

        # Regular prerequisite tool — satisfied if it has been called
        if tool in called_set:
            # Also check its own prerequisites
            sub_missing: list[str] = []
            for child_idx in children.get(node_idx, []):
                ok, child_missing = dfs_check(child_idx)
                if not ok:
                    sub_missing.extend(child_missing)
            return (len(sub_missing) == 0), sub_missing
        else:
            return False, [tool]

    ok, missing = dfs_check(target_idx)
    if ok:
        return True, ""

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique_missing = []
    for t in missing:
        if t not in seen:
            seen.add(t)
            unique_missing.append(t)

    msg = f"需要先调用: {', '.join(unique_missing)}"
    return False, msg


def _collect_leaf_tools(
    node_idx: int,
    nodes: list[Any],
    children: dict[int, list[int]],
) -> list[str]:
    """Recursively collect all leaf tool names reachable from node_idx."""
    result: list[str] = []
    visited: set[int] = set()

    def walk(idx: int) -> None:
        if idx in visited:
            return
        visited.add(idx)
        if idx >= len(nodes):
            return
        node = nodes[idx]
        if isinstance(node, str):
            for child_idx in children.get(idx, []):
                walk(child_idx)
        else:
            tool = _tool_name(node)
            if tool:
                result.append(tool)
            for child_idx in children.get(idx, []):
                walk(child_idx)

    walk(node_idx)
    return result


def parse_dag(task_or_dag: dict[str, Any]) -> StepPlan:
    """Parse a SOPBench DAG into prompt/runtime-friendly structures.

    Returns a representative ordered step sequence for prompt guidance and a
    lightweight immediate-prerequisite map for runtime ordering checks.

    Runtime semantics:
    - AND children are treated as ordering requirements.
    - OR children are treated as required branches (at least one must be called).
    - check_dirgraph_prerequisites enforces the correct OR semantics at runtime.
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
        # OR-branch steps are required (at least one of the group must be called)
        or_group = getattr(step, "or_group", None)
        if or_group:
            required_label = f"required — call at least one of [{', '.join(or_group)}]"
        else:
            required_label = "required" if step.required else "required"
        deps = f" after {', '.join(step.depends_on)}" if step.depends_on else ""
        lines.append(f"{idx}. {step.tool} ({required_label}; params: {params}){deps}")
    lines.append(
        "Respect this order when you choose to use a tool."
    )
    return "\n".join(lines)


def validate_tool_order(
    plan: StepPlan | dict[str, Any] | None,
    attempted_tool: str,
    called_tools: list[str],
) -> dict[str, Any] | None:
    """Return a correction payload if attempted_tool is out of order.

    Uses check_dirgraph_prerequisites for the target tool to enforce proper
    prerequisite checking with correct OR semantics (at least one must be called).
    For non-target tools, uses the immediate_prerequisites map.
    """
    if not attempted_tool or plan is None:
        return None

    if isinstance(plan, dict):
        target_tool = plan.get("target_tool", "")
        prereq_map = plan.get("immediate_prerequisites", {}) or {}
        # Reconstruct dag for dirgraph check — not available from dict form
        dag_for_check = None
    else:
        target_tool = plan.target_tool
        prereq_map = plan.immediate_prerequisites
        dag_for_check = None  # StepPlan doesn't store raw dag

    # For the target tool, use check_dirgraph_prerequisites if we have dag info
    # embedded in the plan dict, otherwise fall through to prereq_map
    if attempted_tool == target_tool:
        # Try to get raw dag from plan dict
        if isinstance(plan, dict):
            raw_dag = plan.get("dag") or plan.get("directed_action_graph")
            if raw_dag:
                ok, missing_msg = check_dirgraph_prerequisites(raw_dag, attempted_tool, called_tools)
                if not ok:
                    # Extract a list of missing tools from the message
                    missing_list = missing_msg.replace("需要先调用: ", "").split(", ") if missing_msg else []
                    first_missing = missing_list[0] if missing_list else "a prerequisite"
                    return {
                        "tool": attempted_tool,
                        "missing": missing_list,
                        "message": (
                            f"You cannot call {attempted_tool} yet. "
                            f"You need to call {first_missing} before {attempted_tool}."
                        ),
                    }
        # Fall through to prereq_map check for target tool too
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
                # Collect all OR branches (not just the first one)
                or_tools: list[str] = []
                for child_idx in branch_children:
                    for t in walk(child_idx, optional=False):  # OR branches are required
                        if t not in or_tools:
                            or_tools.append(t)
                return or_tools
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

        # Collect OR groups for this tool's children
        or_group_tools: list[str] = []
        deps: list[str] = []
        for child_idx in children.get(node_idx, []):
            child_node = nodes[child_idx] if child_idx < len(nodes) else None
            if child_node == "or":
                # Collect all tools in this OR branch
                branch_children = children.get(child_idx, [])
                branch_tools: list[str] = []
                for bc in branch_children:
                    for t in walk(bc, optional=False):
                        if t not in branch_tools:
                            branch_tools.append(t)
                # Mark them as an or_group
                or_group_tools.extend(branch_tools)
                for dep in branch_tools:
                    if dep not in deps:
                        deps.append(dep)
            else:
                for dep in walk(child_idx, optional=optional):
                    if dep not in deps:
                        deps.append(dep)

        if tool not in emitted:
            entry = StepPlanEntry(
                tool=tool,
                required=True,  # All steps are required (OR means pick at least one)
                depends_on=list(deps),
                params=_tool_params(node),
            )
            # Attach or_group metadata if applicable
            if or_group_tools:
                entry.__dict__["or_group"] = or_group_tools  # type: ignore[attr-defined]
            steps.append(entry)
            emitted.add(tool)
        return deps + [tool]

    walk(0, optional=False)
    return steps


def _build_immediate_prerequisites(nodes: list[Any], children: dict[int, list[int]]) -> dict[str, list[str]]:
    """Build immediate prerequisite map.

    OR nodes now return all leaf tools in the branch (as alternatives) so that
    runtime can check "at least one was called".
    """
    prereq_map: dict[str, list[str]] = {}

    def mandatory_frontier(node_idx: int) -> list[str]:
        """Return the immediate tool-level frontier that must be satisfied.

        For AND: all children's frontiers combined.
        For OR: all children's frontiers combined (caller must ensure ≥1 is called).
        """
        if node_idx >= len(nodes):
            return []
        node = nodes[node_idx]

        if isinstance(node, str):
            if node == "or":
                # Return ALL leaf tools in OR branches so runtime knows the options
                acc: list[str] = []
                for child_idx in children.get(node_idx, []):
                    for tool in mandatory_frontier(child_idx):
                        if tool not in acc:
                            acc.append(tool)
                return acc
            if node == "and":
                acc = []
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

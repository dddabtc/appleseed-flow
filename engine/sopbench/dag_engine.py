from __future__ import annotations

import warnings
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


# ---------------------------------------------------------------------------
# Parameter matching helpers
# ---------------------------------------------------------------------------

def _params_match(
    node_params: dict[str, Any],
    actual_args: dict[str, Any],
    func_param_mapping: dict[str, Any],
) -> bool:
    """Check whether actual_args satisfy all constraints in node_params.

    node_params contains symbolic param bindings from the DAG, e.g.::

        {"username": "source_username"}

    func_param_mapping maps DAG parameter placeholder names → actual values::

        {"source_username": "john_doe", "destination_username": "jane_doe"}

    We check: for every (param_name, placeholder) in node_params, if the
    placeholder resolves to a concrete value in func_param_mapping, then
    actual_args[param_name] must equal that resolved value.

    If func_param_mapping is empty (legacy / non-SOPBench path) we fall back
    to name-only matching (always True) so existing behaviour is preserved.
    """
    if not func_param_mapping:
        return True  # no mapping available → can't verify values

    for param_name, placeholder in node_params.items():
        if not isinstance(placeholder, str):
            continue
        resolved = func_param_mapping.get(placeholder)
        if resolved is None:
            continue  # placeholder not in mapping → skip this param
        actual_val = actual_args.get(param_name)
        if actual_val != resolved:
            return False
    return True


def _format_tool_requirement(
    node: Any,
    func_param_mapping: dict[str, Any],
) -> str:
    tool = _tool_name(node)
    if not tool:
        return ""
    params = _tool_params(node)
    if not params:
        return tool

    rendered: list[str] = []
    for param_name, placeholder in params.items():
        value = placeholder
        if isinstance(placeholder, str) and placeholder in func_param_mapping:
            value = func_param_mapping[placeholder]
        rendered.append(f"{param_name}={value}")
    return f"{tool}({', '.join(rendered)})"


def check_dirgraph_prerequisites(
    dag: dict[str, Any] | None,
    tool_name: str,
    called_tools: list[tuple[str, dict[str, Any]] | str],
    func_param_mapping: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Check if all prerequisites for tool_name are satisfied by called_tools.

    CRITICAL 1 fix: called_tools may now be either:
    - list[str]  (legacy, backward-compatible)
    - list[tuple[str, dict]]  (new: (tool_name, actual_args) pairs)

    When called_tools contains tuples and func_param_mapping is provided,
    prerequisite leaf nodes are matched by both tool name AND parameter values.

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
    fpm = func_param_mapping or {}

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

    # Normalise called_tools into a list of (name, args) tuples.
    # Accept both str (legacy) and (str, dict) (new format).
    normalised_calls: list[tuple[str, dict[str, Any]]] = []
    for entry in called_tools:
        if isinstance(entry, tuple) and len(entry) == 2:
            normalised_calls.append((entry[0], entry[1] if isinstance(entry[1], dict) else {}))
        elif isinstance(entry, str):
            normalised_calls.append((entry, {}))

    def _call_satisfies_node(node_idx: int) -> bool:
        """Return True if any entry in normalised_calls satisfies this leaf node."""
        node = nodes[node_idx]
        tool = _tool_name(node)
        if not tool:
            return False
        node_params = _tool_params(node)
        for call_name, call_args in normalised_calls:
            if call_name != tool:
                continue
            if node_params and fpm:
                if _params_match(node_params, call_args, fpm):
                    return True
            else:
                # No param mapping available — name match is sufficient
                return True
        return False

    def dfs_check(node_idx: int) -> tuple[bool, list[str]]:
        """Returns (satisfied, list_of_missing_requirements)."""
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
                child_indices = children.get(node_idx, [])
                for child_idx in child_indices:
                    ok, _ = dfs_check(child_idx)
                    if ok:
                        return True, []
                # None satisfied — collect leaf tools from all branches.
                # Preserve parameter-specific labels so sibling branches that use
                # the same tool (for example source vs destination username
                # checks in transfer_funds) stay distinguishable in the
                # correction message.
                leaf_tools = _collect_leaf_tools(node_idx, nodes, children, fpm)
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

        if tool == tool_name and node_idx == target_idx:
            # This is the target node — check its children (prerequisites)
            missing = []
            for child_idx in children.get(node_idx, []):
                ok, child_missing = dfs_check(child_idx)
                if not ok:
                    missing.extend(child_missing)
            return (len(missing) == 0), missing

        # Regular prerequisite tool — satisfied if it has been called
        # (with matching parameters when fpm is available)
        if _call_satisfies_node(node_idx):
            # Also check its own prerequisites
            sub_missing: list[str] = []
            for child_idx in children.get(node_idx, []):
                ok, child_missing = dfs_check(child_idx)
                if not ok:
                    sub_missing.extend(child_missing)
            return (len(sub_missing) == 0), sub_missing
        else:
            return False, [_format_tool_requirement(node, fpm)]

    ok, missing = dfs_check(target_idx)
    if ok:
        return True, ""

    # Build set of already-called tool names for filtering
    called_tool_names = set()
    for entry in called_tools:
        if isinstance(entry, tuple) and len(entry) == 2:
            called_tool_names.add(entry[0])
        elif isinstance(entry, str):
            called_tool_names.add(entry)

    # Deduplicate while preserving order, and filter out already-called tools
    # so the message only shows truly missing prerequisites
    seen: set[str] = set()
    unique_missing = []
    for t in missing:
        if t not in seen:
            seen.add(t)
            # Extract tool name from formatted requirement like "login_user(username=username, ...)"
            tool_base_name = t.split("(")[0].strip()
            if tool_base_name not in called_tool_names:
                unique_missing.append(t)

    if not unique_missing:
        # All listed tools were already called but subtrees aren't satisfied —
        # fall back to showing the full missing list
        unique_missing = list(dict.fromkeys(missing))

    msg = f"需要先调用: {', '.join(unique_missing)}"
    return False, msg


def _collect_leaf_tools(
    node_idx: int,
    nodes: list[Any],
    children: dict[int, list[int]],
    func_param_mapping: dict[str, Any] | None = None,
) -> list[str]:
    """Recursively collect all leaf tool requirements reachable from node_idx."""
    result: list[str] = []
    visited: set[int] = set()
    fpm = func_param_mapping or {}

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
                result.append(_format_tool_requirement(node, fpm))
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
        # MEDIUM 3 fix: OR-branch steps should indicate "at least one of" semantics
        or_group = step.__dict__.get("or_group", None)
        if or_group:
            required_label = f"required — call at least one of [{', '.join(or_group)}]"
            # Only list one representative dep for OR groups (not all OR options)
            deps_str = ""
        else:
            required_label = "required"
            deps_str = f" after {', '.join(step.depends_on)}" if step.depends_on else ""
        lines.append(f"{idx}. {step.tool} ({required_label}; params: {params}){deps_str}")
    lines.append(
        "Respect this order when you choose to use a tool."
    )
    lines.append(
        f"IMPORTANT: Completing authentication/prerequisite steps is NOT the same as "
        f"completing the task. You MUST call [{plan.target_tool}] to finish."
    )
    return "\n".join(lines)


def validate_tool_order(
    plan: StepPlan | dict[str, Any] | None,
    attempted_tool: str,
    called_tools: list[str],
) -> dict[str, Any] | None:
    """Return a correction payload if attempted_tool is out of order.

    MEDIUM 5: validate_tool_order uses immediate_prerequisites which has AND
    semantics for OR groups (all options listed as required). This can produce
    false positives.

    This function is kept for backward compatibility but is superseded by
    check_dirgraph_prerequisites which enforces correct OR semantics.
    Use check_dirgraph_prerequisites as the authoritative check for the target
    tool when raw DAG is available. validate_tool_order should only be used
    as a fallback when no raw DAG is present.
    """
    warnings.warn(
        "validate_tool_order uses simplified AND semantics for OR groups and may produce "
        "false positives. Use check_dirgraph_prerequisites with the raw DAG for authoritative "
        "prerequisite checking.",
        DeprecationWarning,
        stacklevel=2,
    )
    return _validate_tool_order_impl(plan, attempted_tool, called_tools)


def _validate_tool_order_impl(
    plan: StepPlan | dict[str, Any] | None,
    attempted_tool: str,
    called_tools: list[str],
) -> dict[str, Any] | None:
    """Internal implementation of validate_tool_order without deprecation warning."""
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
    # CRITICAL 2 fix: use node index (not tool name) for deduplication,
    # so same-named tools with different parameter bindings each emit a step.
    emitted: set[int] = set()
    steps: list[StepPlanEntry] = []

    def walk(node_idx: int, optional: bool = False) -> list[str]:
        """Walk subtree; returns list of tool names in traversal order."""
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

        # CRITICAL 2: deduplicate by node_idx, not by tool name
        if node_idx not in emitted:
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
            emitted.add(node_idx)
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

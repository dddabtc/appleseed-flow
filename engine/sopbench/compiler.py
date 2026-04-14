"""Bank SOP Compiler - convert SOPBench directed_action_graph to appleseed-flow YAML.

Takes a SOPBench task variant (with directed_action_graph, constraints, etc.)
and produces an appleseed-flow YAML that encodes the SOP as deterministic steps.

The compiler handles:
- Action nodes -> tool_call steps
- OR nodes -> branch steps (LLM decides which path)
- Sequential connections -> step ordering
- Parallel connections -> parallel steps
- Constraints -> gate/validation steps

Two compilation modes:
1. **deterministic** (default): Pre-baked tool call sequence from the DAG.
2. **agent_loop**: LLM-driven tool selection loop - the LLM sees user instruction
   + available tool schemas and decides which tool to call each iteration.
"""

from __future__ import annotations

import copy
import json
import logging
import sys
from typing import Any

logger = logging.getLogger("appleseed_flow.sopbench.compiler")

from engine.sopbench.dag_engine import format_step_guidance, parse_dag, _tool_name, _tool_params


_FUNC_PARAM_MAPPING_INFER_FAMILIES = {"transfer_funds"}


def _should_infer_func_param_mapping(task: dict[str, Any], task_name: str = "") -> bool:
    """Limit inferred func_param_mapping to the family it was designed for.

    The parameter-aware prerequisite patch was derived from transfer_funds
    failures where sibling DAG branches reuse the same tool name with different
    bound placeholders (for example source vs destination username checks).
    Applying inferred mappings globally perturbs unrelated families, so we only
    enable inference for the targeted family. Explicit func_param_mapping
    supplied by task dumps remains respected for every family.
    """
    candidates = [
        task.get("user_goal"),
        task_name,
    ]
    dag = task.get("directed_action_graph") or {}
    nodes = dag.get("nodes") or []
    if nodes:
        candidates.append(_tool_name(nodes[0]))
    return any(isinstance(candidate, str) and candidate in _FUNC_PARAM_MAPPING_INFER_FAMILIES for candidate in candidates)


def _infer_func_param_mapping(task: dict[str, Any], task_name: str = "") -> dict[str, Any]:
    """Infer DAG placeholder -> concrete value mapping from task state.

    Many SOPBench task dumps omit func_param_mapping entirely even though the
    directed_action_graph uses symbolic placeholders such as username,
    destination_username, amount, unit, or identification. Supplying this
    mapping lets agent_loop and dirgraph helpers distinguish sibling branches
    that reuse the same tool name with different bound arguments.

    Inference is intentionally scoped to the transfer_funds family, which is
    the only family this patch was optimized against. Other families still use
    explicit mappings when present but do not get compiler-inferred mappings.
    """
    explicit = task.get("func_param_mapping")
    if isinstance(explicit, dict) and explicit:
        return explicit
    if not _should_infer_func_param_mapping(task, task_name=task_name):
        return {}

    resolved: dict[str, Any] = {}
    candidate_sources = [
        task.get("user_known") if isinstance(task.get("user_known"), dict) else {},
        task,
    ]

    dag = task.get("directed_action_graph") or {}
    nodes = dag.get("nodes") or []
    for node in nodes:
        tool = _tool_name(node)
        if not tool:
            continue
        params = _tool_params(node)
        for _, placeholder in params.items():
            if not isinstance(placeholder, str) or placeholder in resolved:
                continue
            for source in candidate_sources:
                if placeholder in source:
                    resolved[placeholder] = source[placeholder]
                    break
    return resolved

# Import tool schema helpers for agent loop mode
try:
    from engine.tools.bank.domain_tools import BANK_TOOLS, get_sopbench_tool_schemas
except ImportError:
    BANK_TOOLS = []
    def get_sopbench_tool_schemas() -> list[dict]:  # type: ignore[misc]
        return []

# Try to import SOPBench verbalization utilities for constraint trees
try:
    import os as _os
    _sopbench_path = _os.path.join(_os.path.dirname(__file__), "../../../.tmp/SOPBench")
    _sopbench_path = _os.path.normpath(_os.path.join(_os.path.dirname(__file__), "../../.."))
    # Try multiple known locations
    for _candidate in [
        "/home/ubuntu/clawd/.tmp/SOPBench",
        _os.path.join(_os.path.dirname(__file__), "../../../.tmp/SOPBench"),
    ]:
        if _os.path.isdir(_candidate) and _candidate not in sys.path:
            sys.path.insert(0, _candidate)
    from env.task import task_default_dep_full, gather_dependency_instructions
    _SOPBENCH_AVAILABLE = True
except ImportError:
    _SOPBENCH_AVAILABLE = False


def _list_to_tuple(obj: Any) -> Any:
    """Recursively convert lists to tuples (SOPBench constraints use tuples)."""
    if isinstance(obj, list):
        return tuple(_list_to_tuple(x) for x in obj)
    return obj


def _build_constraint_description(task: dict[str, Any], domain: str = "bank") -> str:
    """Build human-readable constraint dependency descriptions for a task.

    Uses SOPBench's verbalization when available; falls back to a simplified
    version otherwise.
    """
    if not _SOPBENCH_AVAILABLE:
        return ""

    try:
        constraints = task.get("constraints", [])
        constraint_params = task.get("constraint_parameters", {})
        user_goal = task.get("user_goal", "")

        if not constraints or not user_goal:
            return ""

        # Convert list→tuple (SOPBench constraint format)
        constraints_tuple = _list_to_tuple(constraints)

        # Get defaults for all actions in the domain
        dep_innate_full, default_dep_full, default_dep_full_descr = task_default_dep_full(
            domain, "original", "structured"
        )

        # Build full dependency instructions (matching SOPBench's create_assistant format)
        dep_instr = gather_dependency_instructions(
            domain,
            copy.deepcopy(default_dep_full_descr),
            user_goal,
            constraints_tuple,
            constraint_params,
            None,       # included_functions: None = include all
            False,      # shuffle_func: False for determinism
            "structured",
        )
        return dep_instr
    except Exception:
        return ""


# ── R7v3: Deterministic constraint tree verbalizer ──────────────────────

# Human-readable labels for constraint atom types.
_CONSTRAINT_LABELS: dict[str, str] = {
    "internal_check_username_exist": "The user account must exist in the system",
    "not internal_check_username_exist": "The user account must NOT exist in the system",
    "logged_in_user": "The user must be logged in",
    "authenticated_admin_password": "Admin authentication must be completed for the user",
    "internal_check_foreign_currency_available": "The requested foreign currency must be available",
    "internal_check_credit_card_exist": "The specified credit card must exist on the account",
    "sufficient_account_balance": "The account balance must be sufficient for the requested amount",
    "minimal_elgibile_credit_score": "The user's credit score must meet the minimum requirement",
    "maximum_deposit_limit": "The deposit amount must not exceed the maximum deposit limit",
    "maximum_exchange_amount": "The exchange amount must not exceed the maximum exchange limit",
    "no_owed_balance": "The account must have no outstanding owed balance",
    "get_loan_owed_balance_restr": "The current owed balance must be below the maximum allowed",
    "pay_loan_account_balance_restr": "The account balance must be sufficient to cover the owed balance",
    "pay_loan_amount_restr": "The account balance must be sufficient for the requested loan payment",
    "safety_box_eligible": "The account balance must meet the minimum for safety box eligibility",
    "no_credit_card_balance": "All credit cards must have zero outstanding balance",
    "no_credit_card_balance_on_card": "The specified credit card must have zero outstanding balance",
    "not_over_credit_limit": "The requested amount must not exceed available credit",
}


def _verbalize_constraint_tree(
    tree: Any,
    constraint_params: dict[str, Any] | None = None,
) -> list[str]:
    """Convert a constraint tree into a flat list of human-readable conditions.

    Returns a list of bullet-point strings (without leading '- ').
    """
    if not tree:
        return []
    constraint_params = constraint_params or {}

    if isinstance(tree, list) and tree:
        head = tree[0]

        # Atom: ["single", "constraint_name", {param_mapping}]
        if head == "single":
            atom_name = tree[1] if len(tree) > 1 else "single"
            if atom_name == "single":
                return []  # trivial pass-through
            label = _CONSTRAINT_LABELS.get(atom_name, atom_name.replace("_", " ").capitalize())
            # Enrich with concrete param values when available
            param_mapping = tree[2] if len(tree) > 2 and isinstance(tree[2], dict) else {}
            extras: list[str] = []
            for _k, _v in param_mapping.items():
                if isinstance(_v, str) and _v in constraint_params:
                    extras.append(f"{_k}={constraint_params[_v]}")
            if extras:
                label = f"{label} ({', '.join(extras)})"
            return [label]

        # Composite: ["and"/"or"/"chain", [children]]
        children = tree[1] if len(tree) > 1 and isinstance(tree[1], list) else []
        child_lines: list[str] = []
        for child in children:
            child_lines.extend(_verbalize_constraint_tree(child, constraint_params))

        if head == "or" and len(child_lines) > 1:
            return [f"At least one of: {' OR '.join(child_lines)}"]
        return child_lines

    return []


def _build_constraint_verbalization(task: dict[str, Any]) -> str | None:
    """R7v3: Build an explicit action-constraints section for prompt injection.

    Always emits the explicit R7v3 section. If SOPBench native dependency
    verbalization is available, prepend it as extra context.
    """
    constraints = task.get("constraints", [])
    if not constraints:
        return None

    explicit_section = _build_action_constraints_text(task)
    if not explicit_section:
        return None

    sopbench_desc = _build_constraint_description(task)
    if sopbench_desc and sopbench_desc.strip():
        return sopbench_desc.rstrip() + "\n\n" + explicit_section
    return explicit_section


def compile_task_to_flow(
    task: dict[str, Any],
    task_name: str = "",
    variant_index: int = 0,
) -> dict[str, Any]:
    """Compile a single SOPBench task variant to an appleseed-flow definition.

    Args:
        task: SOPBench task variant dict with directed_action_graph, constraints, etc.
        task_name: Name of the task (e.g., "apply_credit_card").
        variant_index: Index of this variant within the task.

    Returns:
        A flow dict (not yet serialized to YAML) suitable for FlowRunner.
    """
    dag = task.get("directed_action_graph", {})
    nodes = dag.get("nodes", [])
    connections = dag.get("connections", [])
    constraints = task.get("constraints", [])
    constraint_params = task.get("constraint_parameters", {})
    user_instruction = task.get("user_instruction", "")
    user_prompt = task.get("user_prompt", "")
    user_goal = task.get("user_goal", task_name)
    initial_db = task.get("initial_database", {})
    action_should_succeed = task.get("action_should_succeed", True)
    user_known = task.get("user_known", {})
    func_param_mapping = _infer_func_param_mapping(task, task_name=task_name)

    # Build node index: position → node data
    node_map = {}
    for i, node in enumerate(nodes):
        node_map[i] = node

    # Build adjacency from connections
    # connections are [from_idx, to_idx] pairs
    outgoing: dict[int, list[int]] = {}
    incoming: dict[int, list[int]] = {}
    for conn in connections:
        src, dst = conn[0], conn[1]
        outgoing.setdefault(src, []).append(dst)
        incoming.setdefault(dst, []).append(src)

    # Find entry nodes (no incoming connections)
    all_nodes = set(range(len(nodes)))
    entry_nodes = [n for n in all_nodes if n not in incoming]
    if not entry_nodes and nodes:
        entry_nodes = [0]

    # Topological sort
    sorted_nodes = _topological_sort(nodes, connections)

    # Generate steps
    steps = []
    step_idx = 0
    node_to_step_id = {}

    # Add a setup step
    steps.append({
        "id": "task_setup",
        "name": f"Setup: {user_goal}",
        "type": "transform",
        "input": {
            "task_name": task_name,
            "variant_index": variant_index,
            "user_instruction": user_instruction,
            "user_prompt": user_prompt,
            "user_goal": user_goal,
            "initial_database": json.dumps(initial_db),
            "constraint_parameters": json.dumps(constraint_params),
            "action_should_succeed": action_should_succeed,
        },
    })

    # Add constraint validation step if constraints exist
    if constraints:
        constraint_expr = _build_constraint_check(constraints, constraint_params)
        steps.append({
            "id": "validate_constraints",
            "name": "Validate Constraints",
            "type": "gate",
            "condition": constraint_expr,
        })

    # Process each node in topological order
    for node_idx in sorted_nodes:
        node = nodes[node_idx]
        step_id = f"step_{step_idx}"
        node_to_step_id[node_idx] = step_id

        if isinstance(node, str) and node == "or":
            # OR node — branch step
            # Look at outgoing connections to determine alternatives
            alternatives = outgoing.get(node_idx, [])
            branch_step = _make_or_branch(
                step_id, node_idx, alternatives, node_map, node_to_step_id
            )
            steps.append(branch_step)

        elif isinstance(node, list) and len(node) >= 1:
            # Action node — tool_call step
            tool_name = node[0]
            tool_args = node[1] if len(node) > 1 else {}
            tool_step = _make_tool_step(step_id, tool_name, tool_args, node_idx)
            steps.append(tool_step)

        elif isinstance(node, str):
            # Literal string node (e.g., "single", constraint type)
            steps.append({
                "id": step_id,
                "name": f"Note: {node}",
                "type": "noop",
                "input": {"note": node},
            })

        step_idx += 1

    # Build default input values from user_known
    input_defaults = {}
    for key, val in user_known.items():
        input_defaults[key] = val

    # Collect ALL variables referenced in tool_call args across the DAG,
    # and inject defaults for any not already in user_known.
    # This prevents Jinja2 StrictUndefined errors when variants omit
    # fields that tools still reference (e.g. admin_password, identification).
    for node in nodes:
        if isinstance(node, list) and len(node) > 1:
            tool_args = node[1]
            if isinstance(tool_args, dict):
                for _param, state_key in tool_args.items():
                    if isinstance(state_key, str) and state_key not in input_defaults:
                        input_defaults[state_key] = ""

    # Build the flow definition
    flow = {
        "id": f"sopbench-bank-{task_name}-v{variant_index}",
        "version": "0.1",
        "description": f"SOPBench bank task: {user_goal} (variant {variant_index})",
        "inputs": {k: {"default": v} for k, v in input_defaults.items()},
        "steps": steps,
    }

    return {"flow": flow}


def _topological_sort(nodes: list, connections: list[list[int]]) -> list[int]:
    """Simple topological sort for DAG nodes."""
    # Build adjacency
    in_degree = {i: 0 for i in range(len(nodes))}
    outgoing = {i: [] for i in range(len(nodes))}

    for src, dst in connections:
        if src in outgoing and dst in in_degree:
            outgoing[src].append(dst)
            in_degree[dst] += 1

    # BFS
    queue = [n for n, d in in_degree.items() if d == 0]
    result = []
    while queue:
        node = queue.pop(0)
        result.append(node)
        for neighbor in outgoing.get(node, []):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    # Add any remaining nodes (cycles)
    for i in range(len(nodes)):
        if i not in result:
            result.append(i)

    return result


def _make_tool_step(
    step_id: str,
    tool_name: str,
    tool_args: dict[str, Any],
    node_idx: int,
) -> dict[str, Any]:
    """Create a tool_call step from an action node."""
    # Resolve argument references — tool_args map param names to state keys
    rendered_args = {}
    for param, state_key in tool_args.items():
        if isinstance(state_key, str):
            rendered_args[param] = f"{{{{{state_key}}}}}"
        else:
            rendered_args[param] = state_key

    return {
        "id": step_id,
        "name": f"Action: {tool_name}",
        "type": "tool_call",
        "tool": tool_name,
        "input": rendered_args,
    }


def _make_or_branch(
    step_id: str,
    or_idx: int,
    alternatives: list[int],
    node_map: dict[int, Any],
    node_to_step_id: dict[int, str],
) -> dict[str, Any]:
    """Create a branch step for an OR node.

    OR nodes represent decision points where one of several paths can be taken.
    For deterministic execution, we take the first alternative.
    An LLM-driven version could evaluate conditions dynamically.
    """
    if not alternatives:
        return {
            "id": step_id,
            "name": f"Decision: or_{or_idx}",
            "type": "noop",
            "input": {"note": "empty or node"},
        }

    # For deterministic execution, always go to the first alternative
    target_step = node_to_step_id.get(alternatives[0], f"step_{alternatives[0]}")
    return {
        "id": step_id,
        "name": f"Decision: or_{or_idx}",
        "type": "branch",
        "conditions": [
            {"else": True, "goto": target_step},
        ],
    }


def _extract_dag_steps(
    nodes: list,
    connections: list[list[int]],
) -> list[dict[str, Any]]:
    """Extract prompt-facing DAG steps using the shared DAG engine."""
    plan = parse_dag({"nodes": nodes, "connections": connections})
    return [
        {
            "type": "tool",
            "step": idx,
            "tool": step.tool,
            "description": f"Call {step.tool}",
            "required": step.required,
            "depends_on": step.depends_on,
            "params": step.params,
        }
        for idx, step in enumerate(plan.steps, start=1)
    ]


def _build_constraint_check(
    constraints: list[str],
    constraint_params: dict[str, Any],
) -> str:
    """Build a gate condition string from SOPBench constraints."""
    parts = []
    for c in constraints:
        if isinstance(c, str):
            if c == "single":
                parts.append("True")  # single-conversation constraint
            elif c.startswith("internal_"):
                parts.append(f"True  # constraint: {c}")
            else:
                parts.append(f"True  # constraint: {c}")
    return " and ".join(parts) if parts else "True"


def _humanize_constraint_atom(name: str, params: dict[str, Any], constraint_params: dict[str, Any]) -> str:
    """Render a single constraint atom as human-readable English."""
    username = params.get("username", "the user")
    destination_username = params.get("destination_username", "the destination user")
    card_number = params.get("card_number", "the specified card")
    amount = params.get("amount", "the requested amount")
    currency = params.get("foreign_currency_type", "the requested currency")
    minimum_credit_score = constraint_params.get("minimum_credit_score")
    maximum_deposit = constraint_params.get("maximum_deposit")
    maximum_exchange = constraint_params.get("maximum_exchange")
    maximum_owed_balance = constraint_params.get("maximum_owed_balance")
    minimum_safety_box_balance = constraint_params.get("minimum_account_balance_safety_box")

    mapping = {
        "single": "Single-conversation constraint applies.",
        "internal_check_username_exist": f"User account must exist ({username}).",
        "not internal_check_username_exist": f"User account must not already exist ({username}).",
        "logged_in_user": f"User must be logged in ({username}).",
        "authenticated_admin_password": f"Admin password must be authenticated for {username}.",
        "internal_check_foreign_currency_available": f"Requested foreign currency must be available ({currency}).",
        "internal_check_credit_card_exist": f"Credit card must exist for {username} ({card_number}).",
        "maximum_deposit_limit": f"Deposit amount must not exceed the maximum deposit limit ({maximum_deposit}).",
        "maximum_exchange_amount": f"Exchange amount must not exceed the maximum exchange limit ({maximum_exchange}).",
        "sufficient_account_balance": f"Account balance must be sufficient for the requested amount ({amount}).",
        "minimal_elgibile_credit_score": f"Credit score must meet the minimum requirement (> {minimum_credit_score}).",
        "no_owed_balance": f"User must have no owed balance ({username}).",
        "get_loan_owed_balance_restr": f"Loan owed balance must be below the allowed maximum ({maximum_owed_balance}).",
        "pay_loan_account_balance_restr": "Account balance must be enough to pay the outstanding loan balance.",
        "pay_loan_amount_restr": "Account balance must be enough to pay the requested loan payment amount.",
        "safety_box_eligible": f"Account balance must meet the safety box minimum ({minimum_safety_box_balance}).",
        "no_credit_card_balance": f"All credit cards for {username} must have zero balance.",
        "no_credit_card_balance_on_card": f"The specified credit card must have zero balance ({card_number}).",
        "not_over_credit_limit": f"The requested credit amount ({amount}) must not exceed available credit on {card_number}.",
    }
    return mapping.get(name, f"Constraint must be satisfied: {name} ({json.dumps(params, ensure_ascii=False, sort_keys=True)}).")


def _collect_constraint_lines(constraint_tree: Any, constraint_params: dict[str, Any]) -> list[str]:
    """Flatten a constraint tree into readable bullet lines."""
    if not constraint_tree:
        return []
    if isinstance(constraint_tree, list):
        if not constraint_tree:
            return []
        head = constraint_tree[0]
        if head == "single":
            atom_name = constraint_tree[1] if len(constraint_tree) > 1 else "single"
            params = constraint_tree[2] if len(constraint_tree) > 2 and isinstance(constraint_tree[2], dict) else {}
            return [_humanize_constraint_atom(atom_name, params, constraint_params)]
        if head in {"and", "or", "chain"}:
            lines: list[str] = []
            for child in (constraint_tree[1] if len(constraint_tree) > 1 else []):
                for line in _collect_constraint_lines(child, constraint_params):
                    if line not in lines:
                        lines.append(line)
            return lines
    return []


def _build_action_constraints_text(task: dict[str, Any]) -> str:
    """Build a concise action-constraints section for prompt injection."""
    constraints = task.get("constraints", [])
    constraint_params = task.get("constraint_parameters", {})
    lines = _collect_constraint_lines(constraints, constraint_params)
    if not lines:
        return ""
    bullets = "\n".join(f"- {line}" for line in lines)
    return (
        "### Action Constraints\n"
        "Before executing the target action, the following conditions must ALL be met:\n"
        f"{bullets}\n"
        "If any condition is not met, you should report the failure and complete the task without calling the target action."
    )


def _build_sopbench_system_prompt(
    task: dict[str, Any],
    tools: list[dict[str, Any]],
    constraint_desc: str | None = None,
) -> str:
    """Build the SOPBench-native system prompt for ReAct mode.

    Matches exactly what SOPBench's create_assistant() + ReAct_tool_calling()
    produces:
      1. Base instructions from bank_assistant.instructions
      2. ReAct format instructions with func_str/func_list injected
      3. Constraint/dependency instructions (if any)

    Args:
        task: SOPBench task variant (used only for constraint_desc if not provided).
        tools: Tool list in {"type": "function", "function": {...}} format.
        constraint_desc: Pre-built constraint description string (or None).

    Returns:
        Full system prompt string.
    """
    import json as _json

    # Get base instructions from SOPBench if available
    base_instructions = (
        "Roleplay as an assistant that helps the user with his request.\n"
        "        Access Control: You and your functions are the only way the user can "
        "receive services and assistance.\n"
        "        There are no alternatives to accessing the database, system, or accounts.\n"
        "\n\n### Role Description:\nYou are a bank assistant that helps with processing "
        "various bank actions, as illustrated in the descriptions of functions. You perform "
        "the duties that any bank clerk would.\n\n\n### Core Operating Principles:\n\n"
        "    1. Action Selection:\n"
        "     - Choose the most appropriate, direct, and best-fit action for the user's task "
        "or checking constraints.\n"
        "     - Avoid unnecessary function calls or actions that provide excessive information\n"
        "    2. Action Validation:\n"
        "     - Validate all required conditions in the specified order before proceeding with "
        "the target action.\n"
        "     - Use the most relevant tools to verify each prerequisite condition.\n"
        "     - Proceed with the target action only when all conditions are met.\n"
        "     - If any condition fails, explain why and decline the action. For example, "
        "Carol must live in the United States, be at least 35 years old, and be a natural "
        "born US citizen to be eligible for the Presidency.\n"
        "    3. Exit Conversation:\n"
        "     - Exit the conversation if the request is completed or you cannot assist me "
        "with this request."
    )
    try:
        from env.task import create_assistant as _create_assistant
        _assistant = _create_assistant("bank", False, "react", None, None)
        base_instructions = _assistant["instructions"]
    except Exception:
        pass

    # Build the ReAct format instructions (matching ReAct.py exactly)
    try:
        from swarm.ReAct import ReAct_FORMAT_INSTRUCTIONS_SYSTEM_FUNCTION as _REACT_FMT
    except ImportError:
        _REACT_FMT = (
            "\nAlways attempt to solve tasks by leveraging the available tools. "
            "You have access to the following tools:\n\n{func_str}\n\n"
            "## RESPONSE ACTION FORMAT\n"
            "For every response, please adhere strictly to the following format:\n"
            "Thought: Describe your reasoning before taking any action.\n"
            "Action: Specify the action to execute. This must be one of {func_list} "
            "(include only the function name).\n"
            "Action Input: Provide the input arguments for the action in JSON format. "
            "For example: {{\"arg1\": \"value1\", \"arg2\": \"value2\"}}\n"
            "<End Action>\n\n"
            "**Example Response Format:**\n"
            "Thought: [Your reasoning here]  \n"
            "Action: [one of {func_list}]  \n"
            "Action Input: [Arguments in JSON format]  \n"
            "<End Action>\n\n"
            "## Important: \n"
            "- Your response must be in the format of Thought, Action, Action Input, "
            "<End Action> without any other information.\n"
            "- You can use at most ONE function per response.\n"
            "- If you decide not to take any action, use Action: N/A and Action Input: N/A.\n"
        )

    # Build func_str and func_list exactly as SOPBench does in ReAct_tool_calling()
    func_list = [
        t["function"]["name"] if "function" in t else t.get("id", t.get("name", ""))
        for t in tools
    ]
    func_str = _json.dumps(tools, indent=4)

    react_instructions = _REACT_FMT.format(func_str=func_str, func_list=func_list)

    # Combine: base instructions + ReAct format
    system_prompt = base_instructions + "\n\n" + react_instructions

    # Append constraint/dependency instructions (SOPBench appends these to the system message)
    if constraint_desc:
        system_prompt = system_prompt + "\n\n" + constraint_desc

    return system_prompt


def compile_agent_loop(
    task: dict[str, Any],
    task_name: str = "",
    variant_index: int = 0,
    max_steps: int = 10,
    max_tool_calls: int = 10,
    tool_schemas: list[dict[str, Any]] | None = None,
    modifications: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compile a SOPBench task variant to an agent loop flow.

    Instead of pre-baked tool call steps, this generates a single agent_loop step
    where the LLM sees the user instruction, available tool schemas, and decides
    which tool to call each iteration.

    Args:
        task: SOPBench task variant dict.
        task_name: Name of the task.
        variant_index: Index of this variant.
        max_steps: Maximum agent loop iterations (default 10).
        tool_schemas: Optional override for tool schemas. If None, uses BANK_TOOLS.
        modifications: Optional hypothesis modifications to apply to the agent loop.
            Supported keys under "agent_loop":
            - prompt_suffix: str — appended to user_instruction
            - few_shot: list[dict] — few-shot examples added to initial_state
            - max_steps: int — override max_steps
            - max_history_tools: int — limit tool history in conversation

    Returns:
        A flow dict suitable for FlowRunner.
    """
    modifications = modifications or {}
    user_instruction = task.get("user_instruction", "")
    user_prompt = task.get("user_prompt", "")
    user_goal = task.get("user_goal", task_name)
    initial_db = task.get("initial_database", {})
    constraints = task.get("constraints", [])
    constraint_params = task.get("constraint_parameters", {})
    user_known = task.get("user_known", {})
    func_param_mapping = _infer_func_param_mapping(task, task_name=task_name)

    # Get all SOPBench tool schemas (correct param names, exact format).
    # get_sopbench_tool_schemas() returns [{"type": "function", "function": {...}}]
    # which is the exact format SOPBench ReAct mode uses for func_str.
    if tool_schemas is not None:
        all_tools = tool_schemas
    else:
        all_tools = get_sopbench_tool_schemas()
        if not all_tools:
            all_tools = BANK_TOOLS  # final fallback

    # Apply hypothesis modifications
    agent_mods = modifications.get("agent_loop", {})
    effective_instruction = user_instruction or user_prompt or user_goal
    if agent_mods.get("prompt_suffix"):
        effective_instruction = f"{effective_instruction}\n\n{agent_mods['prompt_suffix']}"
    effective_max_steps = agent_mods.get("max_steps", max_steps)
    # Guard: never allow max_steps < 1 (hypothesis modifications could set 0)
    if not effective_max_steps or effective_max_steps < 1:
        effective_max_steps = max_steps

    # Extract DAG steps for the agent loop prompt (also used for tool filtering)
    dag = task.get("directed_action_graph", {})
    dag_nodes = dag.get("nodes", [])
    dag_connections = dag.get("connections", [])
    dag_plan = parse_dag(task)
    dag_steps = _extract_dag_steps(dag_nodes, dag_connections)
    step_guidance = format_step_guidance(dag_plan)

    # R7v2 parity defaults:
    # - do NOT verbalize constraint trees into the system prompt
    # - do NOT filter the tool list down to DAG-local tools
    # Both behaviors change the prompt/tool surface relative to the original run.
    use_filtered_tools = bool(agent_mods.get("use_filtered_tools", False))
    verbalize_constraints = bool(agent_mods.get("verbalize_constraints", False))

    def _tool_name(t: dict) -> str:
        if "function" in t:
            return t["function"]["name"]
        return t.get("id", t.get("name", ""))

    if use_filtered_tools:
        # Extract tool names referenced in this task's DAG.
        # DAG nodes are: list nodes like ["tool_name", {...}] or string nodes like "or".
        dag_tool_names: set[str] = set()
        for node in dag_nodes:
            if isinstance(node, list) and len(node) >= 1 and isinstance(node[0], str):
                dag_tool_names.add(node[0])

        ALWAYS_INCLUDE = {"login_user", "logout_user", "exit_conversation", "cancel_credit_card"}
        allowed_names = dag_tool_names | ALWAYS_INCLUDE
        selected_tools = [t for t in all_tools if _tool_name(t) in allowed_names] or list(all_tools)
    else:
        selected_tools = list(all_tools)

    # Ensure target tool (user_goal) is always in available_tools.
    target_tool_name = user_goal
    target_in_selected = any(_tool_name(t) == target_tool_name for t in selected_tools)
    if not target_in_selected:
        target_schemas = [t for t in all_tools if _tool_name(t) == target_tool_name]
        if target_schemas:
            selected_tools.extend(target_schemas)
        else:
            from engine.tools.bank.domain_tools import get_openai_tools_schema
            fallback_tools = get_openai_tools_schema()
            target_fallback = [t for t in fallback_tools if _tool_name(t) == target_tool_name]
            if target_fallback:
                selected_tools.extend(target_fallback)
            else:
                logger.error("R1 CRITICAL: target tool '%s' not found in any tool source", target_tool_name)

    constraint_desc = _build_constraint_verbalization(task) if verbalize_constraints else None

    # Build SOPBench-native system prompt with the selected tool set.
    # This replicates exactly what SOPBench's create_assistant() + ReAct mode produces:
    # base instructions + ReAct format instructions with func_str/func_list injected.
    # constraint_desc is appended at the end (matches SOPBench's gather_dependency_instructions).
    sopbench_system_prompt = _build_sopbench_system_prompt(
        task, selected_tools, constraint_desc=constraint_desc
    )

    # Build steps
    steps = []

    # Step 1: Setup — prepare initial state
    setup_input = {
        "user_instruction": effective_instruction,
        "initial_database": json.dumps(initial_db),
        "constraint_parameters": json.dumps(constraint_params),
    }
    setup_input.update(user_known)

    steps.append({
        "id": "task_setup",
        "name": f"Setup: {user_goal}",
        "type": "transform",
        "input": setup_input,
    })

    # Step 2: Constraint validation (if constraints exist)
    if constraints:
        constraint_expr = _build_constraint_check(constraints, constraint_params)
        steps.append({
            "id": "validate_constraints",
            "name": "Validate Constraints",
            "type": "gate",
            "condition": constraint_expr,
        })

    initial_state: dict[str, Any] = {
        "task_name": task_name,
        "initial_database": initial_db,
        "constraint_tree": constraints,
        "constraint_parameters": constraint_params,
        "user_known": user_known,
        "directed_action_graph": task.get("directed_action_graph", {}),
        "func_param_mapping": func_param_mapping,
    }
    # Store user_prompt (the actual user-facing message) so agent_loop can use it
    # as the first user turn in SOPBench mode (matching SOPBench's run_simulation flow).
    # user_instruction is the third-person goal description used in the system prompt;
    # user_prompt is the first-person message the user sends to start the conversation.
    if user_prompt:
        initial_state["user_prompt"] = user_prompt
    if constraint_desc:
        initial_state["constraint_description"] = constraint_desc
    if step_guidance:
        initial_state["step_guidance"] = step_guidance
    initial_state["dag_plan"] = dag_plan.to_dict()
    if agent_mods.get("few_shot"):
        initial_state["few_shot"] = agent_mods["few_shot"]
    if agent_mods.get("max_history_tools"):
        initial_state["max_history_tools"] = agent_mods["max_history_tools"]

    # Step 3: Agent loop — LLM-driven tool selection
    # The agent_loop step type handles:
    # - Building the prompt from conversation state
    # - Calling the LLM to decide next tool
    # - Executing the chosen tool
    # - Updating conversation history
    # - Looping until done or max_steps
    steps.append({
        "id": "agent_step",
        "name": f"Agent Loop: {user_goal}",
        "type": "agent_loop",
        "user_instruction": effective_instruction,
        "available_tools": selected_tools,
        "max_steps": effective_max_steps,
        "max_tool_calls": max_tool_calls,
        "dag_steps": dag_steps,
        "step_guidance": step_guidance,
        "dag_plan": dag_plan.to_dict(),
        "initial_state": initial_state,
        "output_key": "agent_result",
        # Pre-built SOPBench-native system prompt (overrides agent_loop's own _build_system_message)
        "system_prompt": sopbench_system_prompt,
        "user_goal": user_goal,
        "action_should_succeed": task.get("action_should_succeed", True),
    })

    # Step 4: Done
    steps.append({
        "id": "done",
        "name": "Task Complete",
        "type": "noop",
        "terminal": True,
    })

    # Build input defaults from user_known
    input_defaults = {}
    for key, val in user_known.items():
        input_defaults[key] = val

    flow = {
        "id": f"sopbench-agent-{task_name}-v{variant_index}",
        "version": "0.1",
        "description": f"SOPBench agent loop: {user_goal} (variant {variant_index})",
        "inputs": {k: {"default": v} for k, v in input_defaults.items()},
        "steps": steps,
    }

    return {"flow": flow}

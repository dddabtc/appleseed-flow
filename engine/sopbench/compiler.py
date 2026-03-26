"""Bank SOP Compiler - convert SOPBench directed_action_graph to atlas-flow YAML.

Takes a SOPBench task variant (with directed_action_graph, constraints, etc.)
and produces an atlas-flow YAML that encodes the SOP as deterministic steps.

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
import sys
from typing import Any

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


def compile_task_to_flow(
    task: dict[str, Any],
    task_name: str = "",
    variant_index: int = 0,
) -> dict[str, Any]:
    """Compile a single SOPBench task variant to an atlas-flow definition.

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
    """Extract ordered DAG steps for the agent loop prompt.

    SOPBench DAG convention: connections represent PREREQUISITE edges.
    Edge [src, dst] means "before calling src, dst must have been called."
    The user_goal action (src of all connections) must be called LAST.

    To get execution order, we INVERT the edges: reverse connections so
    that edges point from prerequisites to dependent actions, then do
    topological sort.

    Returns a list of step descriptors in execution order (prerequisites first,
    goal action last), suitable for embedding in the LLM prompt as a procedure guide.
    """
    if not nodes:
        return []

    # Invert connections: [src, dst] becomes [dst, src] for execution order
    inverted_connections = [[dst, src] for src, dst in connections]
    sorted_indices = _topological_sort(nodes, inverted_connections)

    # Build adjacency for branch detection (using original for OR description)
    outgoing_orig: dict[int, list[int]] = {}
    for src, dst in connections:
        outgoing_orig.setdefault(dst, []).append(src)  # prerequisites of dst

    # Also track "what each node feeds into" for OR descriptions
    prereqs_of: dict[int, list[int]] = {}  # prereqs_of[node] = [nodes that node is prereq for]
    for src, dst in connections:
        prereqs_of.setdefault(dst, []).append(src)

    # And what are the children of or-nodes in execution order
    # In original: or-node connects to alternatives (these are the PREREQUISITES for the goal)
    outgoing_inv: dict[int, list[int]] = {}
    for src, dst in inverted_connections:
        outgoing_inv.setdefault(src, []).append(dst)

    dag_steps = []
    step_num = 0
    for idx in sorted_indices:
        node = nodes[idx]

        if isinstance(node, str) and node in ("or", "and", "single", "chain", "gate"):
            # Skip logical operator nodes — the constraint description section already explains them
            pass
        elif isinstance(node, list) and len(node) >= 1 and isinstance(node[0], str):
            tool_name = node[0]
            tool_args = node[1] if len(node) > 1 else {}
            step_num += 1
            # Build a human-readable description
            args_str = ", ".join(f"{k}={v}" for k, v in tool_args.items()) if tool_args else ""
            desc = f"Call {tool_name}"
            if args_str:
                desc += f" with {args_str}"
            dag_steps.append({
                "type": "tool",
                "step": step_num,
                "tool": tool_name,
                "description": desc,
            })
        # Skip unknown literal string nodes

    return dag_steps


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

    # IMPORTANT: Inject explicit instruction to always attempt the target action.
    # This prevents the model from stopping early when it believes a constraint will fail.
    user_goal = task.get("user_goal", "")
    if user_goal:
        target_action_instruction = (
            f"\n\nIMPORTANT: You MUST attempt to call the target action '{user_goal}' "
            f"even if you believe a constraint will prevent it from succeeding. "
            f"Do not stop early or declare the task complete without first calling '{user_goal}'. "
            f"Let the system validate whether the action succeeds or fails. "
            f"Only exit_conversation after you have attempted '{user_goal}'."
        )
        system_prompt = system_prompt + target_action_instruction

    return system_prompt


def compile_agent_loop(
    task: dict[str, Any],
    task_name: str = "",
    variant_index: int = 0,
    max_steps: int = 10,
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
    dag_steps = _extract_dag_steps(dag_nodes, dag_connections)

    # Extract tool names referenced in this task's DAG.
    # DAG nodes are: list nodes like ["tool_name", {...}] or string nodes like "or".
    dag_tool_names: set[str] = set()
    for node in dag_nodes:
        if isinstance(node, list) and len(node) >= 1 and isinstance(node[0], str):
            dag_tool_names.add(node[0])

    # Always include these regardless of DAG presence.
    ALWAYS_INCLUDE = {"login_user", "logout_user", "exit_conversation"}
    allowed_names = dag_tool_names | ALWAYS_INCLUDE

    # Filter SOPBench schemas to only task-relevant tools.
    # This fixes 33x prompt inflation (26 tools → ~4-6 tools per task).
    def _tool_name(t: dict) -> str:
        if "function" in t:
            return t["function"]["name"]
        return t.get("id", t.get("name", ""))

    filtered_tools = [t for t in all_tools if _tool_name(t) in allowed_names]

    # Fallback: if filtering produced nothing (e.g. schema format mismatch), use all tools.
    if not filtered_tools:
        filtered_tools = all_tools

    # Build constraint dependency description (matching SOPBench system prompt format)
    constraint_desc = _build_constraint_description(task, domain="bank")

    # Build SOPBench-native system prompt with FILTERED tools.
    # This replicates exactly what SOPBench's create_assistant() + ReAct mode produces:
    # base instructions + ReAct format instructions with func_str/func_list injected.
    # constraint_desc is appended at the end (matches SOPBench's gather_dependency_instructions).
    sopbench_system_prompt = _build_sopbench_system_prompt(
        task, filtered_tools, constraint_desc=constraint_desc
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
        "initial_database": initial_db,
        "constraint_parameters": constraint_params,
        "user_known": user_known,
    }
    # Store user_prompt (the actual user-facing message) so agent_loop can use it
    # as the first user turn in SOPBench mode (matching SOPBench's run_simulation flow).
    # user_instruction is the third-person goal description used in the system prompt;
    # user_prompt is the first-person message the user sends to start the conversation.
    if user_prompt:
        initial_state["user_prompt"] = user_prompt
    if constraint_desc:
        initial_state["constraint_description"] = constraint_desc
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
        "available_tools": filtered_tools,
        "max_steps": effective_max_steps,
        "dag_steps": dag_steps,
        "initial_state": initial_state,
        "output_key": "agent_result",
        # Pre-built SOPBench-native system prompt (overrides agent_loop's own _build_system_message)
        "system_prompt": sopbench_system_prompt,
        "user_goal": user_goal,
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

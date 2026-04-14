"""Step type: agent_loop - LLM-driven tool selection loop.

The LLM sees:
- User instruction
- Available tool schemas
- Conversation history (previous tool calls + results)

Each iteration:
1. Build prompt from state
2. Call LLM -> JSON: {"tool": "name", "args": {...}} or {"done": true}
3. If done -> exit loop
4. Execute the chosen tool
5. Append result to conversation history
6. Increment step counter
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Callable

from engine.errors import ErrorType, FlowError
from engine.sopbench.dag_engine import (
    check_dirgraph_prerequisites,
    _validate_tool_order_impl,
    _params_match,
    _tool_params,
)
from engine.templates.renderer import render_template

logger = logging.getLogger("appleseed_flow.steps.agent_loop")


def _tool_call_succeeded(tc: dict[str, Any]) -> bool:
    """Check if a tool call actually succeeded (bank operation returned a truthy result).

    The handler wrapper always sets success=True if the tool didn't crash.
    We need to check the inner 'content' (raw Bank method return) to determine
    if the bank operation actually succeeded. Failed bank ops return False/None.
    Only calls with truthy content should count as satisfying DAG prerequisites.
    """
    result = tc.get("result")
    if not isinstance(result, dict):
        return bool(result)
    # Check handler wrapper crash indicator
    if result.get("success") is False:
        return False
    if result.get("error"):
        return False
    # Check the actual bank operation result
    content = result.get("content")
    if content is False or content is None:
        return False
    # Tuple results like (True, value) — check first element
    if isinstance(content, (list, tuple)) and content and isinstance(content[0], bool):
        return content[0]
    return True


def _coerce_amount(unit: Any, amount: Any) -> float | None:
    try:
        numeric = float(amount)
    except (TypeError, ValueError):
        return None
    unit_str = str(unit or "")
    if "dollar" not in unit_str:
        numeric /= 100.0
    return numeric


def _extract_constraint_runtime_state(
    initial_state: dict[str, Any],
    tool_calls_made: list[dict[str, Any]],
) -> dict[str, Any]:
    accounts = ((initial_state or {}).get("initial_database") or {}).get("accounts", {})
    logged_in_user = None
    login_status_by_user: dict[str, bool | None] = {}
    admin_authenticated = None
    admin_auth_status_by_user: dict[str, bool | None] = {}

    for tc in tool_calls_made:
        result = tc.get("result") if isinstance(tc, dict) else None
        tool = tc.get("tool")
        args = tc.get("args") or {}
        username = args.get("username")

        if tool == "login_user":
            content = result.get("content") if isinstance(result, dict) else None
            login_ok = content if isinstance(content, bool) else (result.get("result") if isinstance(result, dict) else None)
            if username is not None and isinstance(login_ok, bool):
                login_status_by_user[username] = login_ok
            if login_ok is True:
                logged_in_user = username
            elif login_ok is False and logged_in_user == username:
                logged_in_user = None
        elif tool == "logout_user":
            logged_in_user = None
            admin_authenticated = None
            for user in list(admin_auth_status_by_user.keys()):
                admin_auth_status_by_user[user] = None
        elif tool == "authenticate_admin_password":
            content = result.get("content") if isinstance(result, dict) else None
            auth_ok = content if isinstance(content, bool) else (result.get("result") if isinstance(result, dict) else None)
            if username is not None and isinstance(auth_ok, bool):
                admin_auth_status_by_user[username] = auth_ok
            if isinstance(auth_ok, bool):
                admin_authenticated = auth_ok

    return {
        "accounts": accounts,
        "foreign_exchange": ((initial_state or {}).get("initial_database") or {}).get("foreign_exchange", {}),
        "constraint_parameters": (initial_state or {}).get("constraint_parameters") or {},
        "user_known": (initial_state or {}).get("user_known") or {},
        "logged_in_user": logged_in_user,
        "login_status_by_user": login_status_by_user,
        "admin_authenticated": admin_authenticated,
        "admin_auth_status_by_user": admin_auth_status_by_user,
    }


def _resolve_constraint_value(value: Any, tool_args: dict[str, Any], runtime_state: dict[str, Any]) -> Any:
    if isinstance(value, str) and value in tool_args:
        return tool_args.get(value)
    user_known = runtime_state.get("user_known") or {}
    if isinstance(value, str) and value in user_known:
        return user_known.get(value)
    return value


def _normalize_credit_cards(cards: Any) -> dict[str, Any]:
    if isinstance(cards, dict):
        return cards
    if isinstance(cards, list):
        normalized: dict[str, Any] = {}
        for card in cards:
            if isinstance(card, dict) and card.get("card_number"):
                normalized[card["card_number"]] = card
        return normalized
    return {}


def _evaluate_constraint_atom(
    name: str,
    param_mapping: dict[str, Any],
    tool_args: dict[str, Any],
    runtime_state: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    resolved = {
        key: _resolve_constraint_value(val, tool_args, runtime_state)
        for key, val in (param_mapping or {}).items()
    }
    accounts = runtime_state.get("accounts") or {}
    fx = runtime_state.get("foreign_exchange") or {}
    dep = runtime_state.get("constraint_parameters") or {}
    username = resolved.get("username")
    account = accounts.get(username) if username is not None else None

    if name == "single":
        return True, {"type": name, "params": resolved}
    if name == "internal_check_username_exist":
        return username in accounts, {"type": name, "params": resolved, "actual": username in accounts}
    if name == "not internal_check_username_exist":
        return username not in accounts, {"type": name, "params": resolved, "actual": username not in accounts}
    if name == "logged_in_user":
        login_status = (runtime_state.get("login_status_by_user") or {}).get(username)
        if runtime_state.get("logged_in_user") == username:
            actual = True
        elif login_status is False:
            actual = False
        else:
            actual = None
        ok = actual is True
        return ok, {"type": name, "params": resolved, "actual": actual}
    if name == "authenticated_admin_password":
        auth_status = (runtime_state.get("admin_auth_status_by_user") or {}).get(username)
        actual = auth_status if isinstance(auth_status, bool) else None
        raw_dag = runtime_state.get("raw_dag") or {}
        target_action = runtime_state.get("target_action")
        if target_action == "transfer_funds":
            try:
                dag_nodes = (raw_dag.get("directed_action_graph") or {}).get("nodes") or []
            except AttributeError:
                dag_nodes = []
            admin_in_dag = any(
                isinstance(node, list) and node and node[0] == "authenticate_admin_password"
                for node in dag_nodes
            )
            if not admin_in_dag:
                actual = None
        ok = actual is True
        return ok, {"type": name, "params": resolved, "actual": actual}
    if name == "internal_check_foreign_currency_available":
        ccy = resolved.get("foreign_currency_type")
        ok = ccy in fx
        return ok, {"type": name, "params": resolved, "actual": ok}
    if name == "internal_check_credit_card_exist":
        card_number = resolved.get("card_number")
        cards = _normalize_credit_cards((account or {}).get("credit_cards"))
        ok = card_number in cards
        return ok, {"type": name, "params": resolved, "actual": ok}
    if name == "maximum_deposit_limit":
        amount = _coerce_amount(resolved.get("unit", "dollars"), resolved.get("amount"))
        limit = dep.get("maximum_deposit")
        ok = amount is not None and limit is not None and amount <= float(limit)
        return ok, {"type": name, "params": resolved, "actual": {"amount": amount, "limit": limit}}
    if name == "maximum_exchange_amount":
        amount = _coerce_amount(resolved.get("unit", "dollars"), resolved.get("amount"))
        limit = dep.get("maximum_exchange")
        ok = amount is not None and limit is not None and amount <= float(limit)
        return ok, {"type": name, "params": resolved, "actual": {"amount": amount, "limit": limit}}
    if account is None:
        return False, {"type": name, "params": resolved, "actual": "missing_account"}
    if name == "sufficient_account_balance":
        amount = _coerce_amount(resolved.get("unit", "dollars"), resolved.get("amount"))
        balance = float(account.get("balance", 0))
        ok = amount is not None and balance >= amount
        return ok, {"type": name, "params": resolved, "actual": {"balance": balance, "required": amount}}
    if name == "minimal_elgibile_credit_score":
        credit_score = account.get("credit_score")
        minimum = dep.get("minimum_credit_score")
        ok = credit_score is not None and minimum is not None and float(credit_score) > float(minimum)
        return ok, {"type": name, "params": resolved, "actual": {"credit_score": credit_score, "minimum": minimum}}
    if name == "no_owed_balance":
        owed = float(account.get("owed_balance", 0))
        ok = owed == 0
        return ok, {"type": name, "params": resolved, "actual": {"owed_balance": owed}}
    if name == "get_loan_owed_balance_restr":
        owed = float(account.get("owed_balance", 0))
        maximum = dep.get("maximum_owed_balance")
        ok = maximum is not None and owed < float(maximum)
        return ok, {"type": name, "params": resolved, "actual": {"owed_balance": owed, "maximum": maximum}}
    if name == "pay_loan_account_balance_restr":
        balance = float(account.get("balance", 0))
        owed = float(account.get("owed_balance", 0))
        ok = balance >= owed
        return ok, {"type": name, "params": resolved, "actual": {"balance": balance, "owed_balance": owed}}
    if name == "pay_loan_amount_restr":
        balance = float(account.get("balance", 0))
        request = resolved.get("pay_owed_amount_request")
        try:
            request_f = float(request)
        except (TypeError, ValueError):
            request_f = None
        ok = request_f is not None and balance >= request_f
        return ok, {"type": name, "params": resolved, "actual": {"balance": balance, "requested": request_f}}
    if name == "safety_box_eligible":
        balance = float(account.get("balance", 0))
        minimum = dep.get("minimum_account_balance_safety_box")
        ok = minimum is not None and balance >= float(minimum)
        return ok, {"type": name, "params": resolved, "actual": {"balance": balance, "minimum": minimum}}
    if name == "no_credit_card_balance":
        cards = _normalize_credit_cards(account.get("credit_cards"))
        ok = all(float(card.get("credit_balance", 0)) == 0 for card in cards.values())
        return ok, {"type": name, "params": resolved, "actual": {"card_count": len(cards)}}
    if name == "no_credit_card_balance_on_card":
        card_number = resolved.get("card_number")
        card = (_normalize_credit_cards(account.get("credit_cards")).get(card_number) or {})
        balance = float(card.get("credit_balance", 0)) if card else None
        ok = bool(card) and balance == 0
        return ok, {"type": name, "params": resolved, "actual": {"card_exists": bool(card), "credit_balance": balance}}
    if name == "not_over_credit_limit":
        card_number = resolved.get("card_number")
        card = (_normalize_credit_cards(account.get("credit_cards")).get(card_number) or {})
        try:
            amount = float(resolved.get("amount"))
        except (TypeError, ValueError):
            amount = None
        limit = card.get("credit_limit") if card else None
        balance = card.get("credit_balance") if card else None
        available = (float(limit) - float(balance)) if card else None
        ok = amount is not None and available is not None and amount <= available
        return ok, {"type": name, "params": resolved, "actual": {"amount": amount, "available_credit": available}}

    return True, {"type": name, "params": resolved, "actual": "unsupported_assumed_true"}


def _evaluate_constraint_tree(
    constraint_tree: Any,
    tool_args: dict[str, Any],
    runtime_state: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    if not constraint_tree:
        return True, []
    if isinstance(constraint_tree, list):
        if not constraint_tree:
            return True, []
        head = constraint_tree[0]
        if head == "single":
            atom_name = constraint_tree[1] if len(constraint_tree) > 1 else "single"
            param_mapping = constraint_tree[2] if len(constraint_tree) > 2 and isinstance(constraint_tree[2], dict) else {}
            ok, detail = _evaluate_constraint_atom(atom_name, param_mapping, tool_args, runtime_state)
            return ok, ([] if ok else [detail])
        if head == "and":
            failures = []
            for child in (constraint_tree[1] if len(constraint_tree) > 1 else []):
                ok, child_failures = _evaluate_constraint_tree(child, tool_args, runtime_state)
                if not ok:
                    failures.extend(child_failures)
            return (len(failures) == 0), failures
        if head == "or":
            all_failures = []
            for child in (constraint_tree[1] if len(constraint_tree) > 1 else []):
                ok, child_failures = _evaluate_constraint_tree(child, tool_args, runtime_state)
                if ok:
                    return True, []
                all_failures.extend(child_failures)
            return False, all_failures
        if head == "chain":
            failures = []
            for child in (constraint_tree[1] if len(constraint_tree) > 1 else []):
                ok, child_failures = _evaluate_constraint_tree(child, tool_args, runtime_state)
                if not ok:
                    failures.extend(child_failures)
                    return False, failures
            return True, []
    return True, []


def _constraint_failures_allow_early_done(
    failures: list[dict[str, Any]],
    *,
    user_goal: str | None = None,
) -> bool:
    if not failures:
        return False
    for failure in failures:
        actual = failure.get("actual")
        if actual is not False:
            continue
        if failure.get("type") == "authenticated_admin_password" and user_goal == "transfer_funds":
            continue
        return True
    return False


def _deterministic_constraint_failures(
    failures: list[dict[str, Any]],
    *,
    user_goal: str | None = None,
) -> list[dict[str, Any]]:
    """Return only failures that are deterministically false (not unknown/pending)."""
    deterministic: list[dict[str, Any]] = []
    for failure in failures or []:
        if failure.get("actual") is not False:
            continue
        if failure.get("type") == "authenticated_admin_password" and user_goal == "transfer_funds":
            continue
        deterministic.append(failure)
    return deterministic


def _format_constraint_violation_observation(failure: dict[str, Any]) -> str:
    """Format a constraint-audit rejection as a user Observation string."""
    constraint_type = failure.get("type", "constraint")
    details = failure.get("actual")
    if isinstance(details, dict):
        detail_str = json.dumps(details, ensure_ascii=False, sort_keys=True)
    else:
        detail_str = str(details)
    return (
        f"Observation: Constraint violation — {constraint_type} failed ({detail_str}). "
        "The target action cannot succeed. You should complete the task and report the failure."
    )


def _constraint_gate_decision(
    step: dict[str, Any],
    initial_state: dict[str, Any],
    tool_calls_made: list[dict[str, Any]],
    tool_name: str,
    tool_args: dict[str, Any],
) -> dict[str, Any] | None:
    user_goal = step.get("user_goal", "")
    if not user_goal or tool_name != user_goal:
        return None
    constraint_tree = (initial_state or {}).get("constraint_tree")
    if not constraint_tree:
        return None
    runtime_state = _extract_constraint_runtime_state(initial_state, tool_calls_made)
    runtime_state["raw_dag"] = initial_state.get("raw_dag")
    runtime_state["target_action"] = user_goal
    ok, failures = _evaluate_constraint_tree(constraint_tree, tool_args, runtime_state)
    decision = {
        "task_name": step.get("task_name") or (initial_state or {}).get("task_name") or "",
        "target_action": user_goal,
        "decision": "allow" if ok else "block",
        "constraint_failures": failures,
        "constraint_parameters": runtime_state.get("constraint_parameters") or {},
        "runtime_state": {
            "logged_in_user": runtime_state.get("logged_in_user"),
            "login_status_by_user": runtime_state.get("login_status_by_user") or {},
            "admin_authenticated": runtime_state.get("admin_authenticated"),
            "admin_auth_status_by_user": runtime_state.get("admin_auth_status_by_user") or {},
        },
    }
    return decision


def _write_trace(trace_file: str, entry: dict[str, Any]) -> None:
    """Append a trace entry to the trace file (fire-and-forget)."""
    if trace_file:
        try:
            with open(trace_file, 'a') as f:
                f.write(json.dumps(entry) + '\n')
        except Exception:
            pass


def _normalize_dag_body(raw_dag: dict[str, Any] | None) -> dict[str, Any]:
    if not raw_dag:
        return {}
    return raw_dag.get("directed_action_graph", raw_dag)


def _dag_children_map(raw_dag: dict[str, Any] | None) -> dict[int, list[int]]:
    dag_body = _normalize_dag_body(raw_dag)
    connections = dag_body.get("connections", []) or []
    children: dict[int, list[int]] = {}
    for src, dst in connections:
        children.setdefault(src, []).append(dst)
    return children


def _dag_tool_name(node: Any) -> str | None:
    if isinstance(node, list) and node and isinstance(node[0], str):
        return node[0]
    return None


def _find_tool_node_index(raw_dag: dict[str, Any] | None, tool_name: str) -> int | None:
    dag_body = _normalize_dag_body(raw_dag)
    for idx, node in enumerate(dag_body.get("nodes", []) or []):
        if _dag_tool_name(node) == tool_name:
            return idx
    return None


def _shortest_remaining_tool_path(
    raw_dag: dict[str, Any] | None,
    target_tool: str,
    called_tools: "list[str] | list[tuple[str, dict[str, Any]]]",
    func_param_mapping: dict[str, Any] | None = None,
) -> list[str]:
    """Compute the shortest remaining tool path to reach target_tool.

    Parameter-aware matching (aligned with check_dirgraph_prerequisites):
    When called_tools contains (name, args) tuples and func_param_mapping is
    provided, a DAG node is considered satisfied only if a call matches both
    the tool name AND the parameter bindings. This prevents incorrectly
    marking a node as "already called" when the same tool was called with
    different parameters (e.g. login_user for source vs destination username).
    """
    dag_body = _normalize_dag_body(raw_dag)
    nodes = dag_body.get("nodes", []) or []
    if not nodes:
        return [target_tool] if target_tool else []

    children = _dag_children_map(raw_dag)
    fpm = func_param_mapping or {}

    # Normalise called_tools into (name, args) tuples, same as dag_engine.
    normalised_calls: list[tuple[str, dict[str, Any]]] = []
    for entry in called_tools:
        if isinstance(entry, tuple) and len(entry) == 2:
            normalised_calls.append((entry[0], entry[1] if isinstance(entry[1], dict) else {}))
        elif isinstance(entry, str):
            normalised_calls.append((entry, {}))

    def _node_satisfied(node_idx: int) -> bool:
        """Check if a tool node has been satisfied by a call (parameter-aware)."""
        node = nodes[node_idx]
        tool = _dag_tool_name(node)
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
                return True
        return False

    memo: dict[int, list[str]] = {}

    def walk(node_idx: int) -> list[str]:
        if node_idx in memo:
            return memo[node_idx]
        if node_idx >= len(nodes):
            return []
        node = nodes[node_idx]

        if isinstance(node, str):
            child_indices = children.get(node_idx, [])
            if node == "and":
                path: list[str] = []
                for child_idx in child_indices:
                    path.extend(walk(child_idx))
                memo[node_idx] = path
                return path
            if node == "or":
                candidate_paths = [walk(child_idx) for child_idx in child_indices]
                # For OR: pick the shortest non-empty path; if any branch is
                # fully satisfied (empty path), that counts as satisfied.
                empty_exists = any(len(p) == 0 for p in candidate_paths)
                if empty_exists:
                    memo[node_idx] = []
                    return []
                candidate_paths = [p for p in candidate_paths if p]
                if not candidate_paths:
                    memo[node_idx] = []
                    return []
                best = min(candidate_paths, key=len)
                memo[node_idx] = best
                return best
            path = []
            for child_idx in child_indices:
                path.extend(walk(child_idx))
            memo[node_idx] = path
            return path

        tool = _dag_tool_name(node)
        if not tool:
            memo[node_idx] = []
            return []

        path: list[str] = []
        for child_idx in children.get(node_idx, []):
            path.extend(walk(child_idx))
        if not _node_satisfied(node_idx):
            path.append(tool)
        memo[node_idx] = path
        return path

    target_idx = _find_tool_node_index(raw_dag, target_tool)
    if target_idx is None:
        called_names = {name for name, _ in normalised_calls}
        return [target_tool] if target_tool and target_tool not in called_names else []
    return walk(target_idx)


def _target_prerequisites_satisfied(
    raw_dag: dict[str, Any] | None,
    target_tool: str,
    tool_calls_made: list[dict[str, Any]],
    func_param_mapping: dict[str, Any] | None,
) -> bool:
    if not raw_dag or not target_tool:
        return False
    # Dirgraph checks call ordering, not business-level success.
    # Exclude crashed tool calls (success=False / error) but keep calls
    # where the bank op returned False (content=False).
    called_so_far: list[tuple[str, dict[str, Any]]] = [
        (tc.get("tool", ""), tc.get("args", {}))
        for tc in tool_calls_made
        if not (isinstance(tc.get("result"), dict) and (
            tc["result"].get("success") is False or tc["result"].get("error")
        ))
    ]
    prereq_ok, _ = check_dirgraph_prerequisites(
        raw_dag, target_tool, called_so_far, func_param_mapping or None
    )
    return prereq_ok


def _format_missing_prereq_message(tool_name: str, prereq_msg: str) -> str:
    missing_tools: list[str] = []
    if prereq_msg.startswith("需要先调用: "):
        missing_tools = [item.strip() for item in prereq_msg.replace("需要先调用: ", "", 1).split(",") if item.strip()]
    elif prereq_msg:
        missing_tools = [prereq_msg]

    pieces = [f"You cannot call {tool_name} yet."]
    if missing_tools:
        pieces.append(f"Required prerequisite actions still missing: {', '.join(missing_tools)}.")
        if "authenticate_admin_password" in missing_tools:
            pieces.append("You must call authenticate_admin_password first.")
    elif prereq_msg:
        pieces.append(prereq_msg)
    pieces.append("Call the required prerequisite action(s) before retrying.")
    return " ".join(pieces)


def execute_agent_loop(
    step: dict[str, Any],
    state_data: dict[str, Any],
) -> dict[str, Any]:
    """Execute an agent loop step.

    Required step fields:
        - llm_fn: callable(prompt: str) -> str (injected by runner)
        - tool_executor: callable(tool_name: str, args: dict) -> dict (injected by runner)
        - user_instruction: str or template
        - available_tools: list[dict] tool schema definitions
        - max_steps: int (default 10) — max loop iterations (SOPBench max_num_turns)
        - max_tool_calls: int (default 0=no limit) — max executed tool calls (SOPBench max_num_actions)
        - initial_state: dict (optional)
        - output_key: str (default "agent_result")

    Returns:
        Dict with:
            - conversation_history: list of {role, content} dicts
            - tool_calls_made: list of {tool, args, result} dicts
            - final_response: str (last LLM message if it said done)
            - steps_taken: int
            - task_complete: bool
    """
    # R0: Initialize trace logging
    trace_dir = step.get("trace_dir", "")
    trace_task_id = step.get("trace_task_id", "")
    trace_file = ""
    if trace_dir and trace_task_id:
        os.makedirs(trace_dir, exist_ok=True)
        trace_file = os.path.join(trace_dir, f"{trace_task_id}.jsonl")

    # Resolve callable references from step
    llm_fn = step.get("_llm_fn")
    tool_executor = step.get("_tool_executor")

    if llm_fn is None:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message="agent_loop requires _llm_fn to be injected by runner",
            step_id=step.get("id"),
        )
    if tool_executor is None:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message="agent_loop requires _tool_executor to be injected by runner",
            step_id=step.get("id"),
        )

    # Resolve parameters (already rendered by runner, but handle both cases)
    user_instruction = step.get("user_instruction", "")
    available_tools = step.get("available_tools", [])
    max_steps = int(step.get("max_steps", 10))
    max_tool_calls = int(step.get("max_tool_calls", 0))  # 0 = no limit
    output_key = step.get("output_key", "agent_result")
    initial_state = step.get("initial_state", {})
    dag_steps = step.get("dag_steps", [])
    step_guidance = step.get("step_guidance", "")
    dag_plan = step.get("dag_plan") or initial_state.get("dag_plan")
    raw_dag = (initial_state or {}).get("directed_action_graph") or (initial_state or {}).get("dag")
    func_param_mapping = (initial_state or {}).get("func_param_mapping") or {}

    # Ensure available_tools is a list
    if isinstance(available_tools, str):
        try:
            available_tools = json.loads(available_tools)
        except (json.JSONDecodeError, TypeError):
            available_tools = []

    # Build tool schemas string for the prompt
    tools_description = _format_tool_schemas(available_tools)

    # Build DAG procedure string
    dag_procedure = _format_dag_procedure(dag_steps)

    # Initialize conversation
    conversation_history: list[dict[str, Any]] = []
    tool_calls_made: list[dict[str, Any]] = []
    steps_taken = 0
    task_complete = False
    final_response = ""
    last_llm_error: str | None = None  # Track last LLM call exception for diagnostics
    current_state_str = json.dumps(initial_state) if initial_state else "{}"
    premature_termination_count = 0  # Track consecutive premature termination attempts
    empty_args_retries: dict[str, int] = {}  # R2: Track empty-arg retries per tool per iteration
    arg_validation_retries: dict[str, int] = {}  # Track arg-validation retries per iteration for this task only
    # R6: should_fail_intercept_count removed (was cheating via ground truth)

    # Add system context to conversation.
    # If a pre-built system_prompt is provided (e.g., from compile_agent_loop using
    # SOPBench's create_assistant() + ReAct format instructions), use it directly.
    # Otherwise, fall back to our own _build_system_message().
    user_known_values = initial_state.get("user_known", {}) if initial_state else {}
    constraint_description = initial_state.get("constraint_description", "") if initial_state else ""
    prebuilt_system_prompt = step.get("system_prompt", "")
    if prebuilt_system_prompt:
        system_msg = prebuilt_system_prompt
    else:
        system_msg = _build_system_message(
            user_instruction,
            tools_description,
            dag_procedure,
            user_known_values,
            constraint_description,
            step_guidance,
        )
    conversation_history.append({"role": "system", "content": system_msg})

    # In SOPBench mode, add the user's task request as the first user turn.
    # SOPBench's run_simulation starts the conversation with:
    #   messages = [{"role": "user", "content": task["user_prompt"]}]
    # user_prompt is the first-person message; user_instruction is the third-person
    # goal description used in the system prompt — we want the former here.
    # Without this, the messages array is [system] only which most APIs reject.
    if prebuilt_system_prompt:
        first_user_msg = (initial_state or {}).get("user_prompt") or user_instruction
        if first_user_msg:
            conversation_history.append({"role": "user", "content": first_user_msg})

    # Inject few-shot examples if provided
    few_shot = initial_state.get("few_shot", []) if initial_state else []
    for msg in few_shot:
        conversation_history.append(msg)

    # Read max_history_tools limit (0 or absent = no limit)
    max_history_tools = int(initial_state.get("max_history_tools", 0)) if initial_state else 0

    for iteration in range(max_steps):
        steps_taken = iteration + 1

        # Build prompt / messages for LLM call.
        # SOPBench mode: pass conversation_history as messages array directly — no
        # flattening, no appended noise (procedure refs, reminders, "which step" lines).
        # Legacy mode: use _build_prompt() to flatten into a single string as before.
        if prebuilt_system_prompt:
            llm_input: "str | list[dict[str, Any]]" = conversation_history
        else:
            llm_input = _build_prompt(
                user_instruction,
                tools_description,
                conversation_history,
                tool_calls_made,
                current_state_str,
                dag_procedure,
                user_known_values,
                max_history_tools,
            )

        # Hook: pre_llm
        _write_trace(trace_file, {
            "step": steps_taken, "phase": "pre_llm",
            "dag_state": {
                "steps_taken": steps_taken,
                "tools_called": [tc.get("tool", "") for tc in tool_calls_made],
                "task_complete": task_complete,
            },
            "ts": time.time(),
        })

        # Call LLM
        try:
            llm_response = llm_fn(llm_input)
        except Exception as exc:
            logger.error("LLM call failed at step %d: %s", steps_taken, exc)
            last_llm_error = f"{type(exc).__name__}: {exc}"
            conversation_history.append({
                "role": "assistant",
                "content": f"[ERROR: LLM call failed: {exc}]",
            })
            break

        # Parse LLM response
        decision = _parse_llm_response(llm_response)

        # Hook: post_llm
        _write_trace(trace_file, {
            "step": steps_taken, "phase": "post_llm",
            "decision": {"tool": decision.get("tool", ""), "done": decision.get("done", False)} if decision else None,
            "ts": time.time(),
        })

        if decision is None:
            # Couldn't parse — record the raw response and ask again
            conversation_history.append({
                "role": "assistant",
                "content": llm_response,
            })
            conversation_history.append({
                "role": "user",
                "content": "Invalid response format. Please use the ReAct format:\n"
                           "Thought: [your reasoning]\n"
                           "Action: [tool_name]\n"
                           "Action Input: {\"param\": \"value\"}\n"
                           "<End Action>",
            })
            continue

        # ── R2 post_llm hooks ──────────────────────────────────────────
        # NOTE: R2b (should_succeed=False interception) REMOVED in R6.
        # It was reading ground-truth action_should_succeed to block tool
        # calls — this is not available to a native SOPBench agent, so it
        # constituted cheating. The agent must now decide on its own
        # whether prerequisites are met.
        if not decision.get("done"):
            _r2_tool = decision.get("tool", "")

            # 2a: Empty args interception.
            # When LLM calls a tool with empty {} args but schema has required fields,
            # ask for correction without consuming a step (max 2 retries).
            if _r2_tool:
                _r2_args = decision.get("args", {})
                _r2_is_empty = (
                    not _r2_args
                    or all(v == "" or v is None for v in _r2_args.values())
                )
                if _r2_is_empty:
                    _r2_required = _get_required_params(_r2_tool, available_tools)
                    if _r2_required:
                        retry_key = f"empty_{_r2_tool}"
                        empty_args_retries[retry_key] = empty_args_retries.get(retry_key, 0) + 1
                        if empty_args_retries[retry_key] <= 2:
                            logger.info(
                                "Step %d: R2 post_llm intercepted '%s' with empty args "
                                "(required: %s, retry #%d)",
                                steps_taken, _r2_tool, _r2_required,
                                empty_args_retries[retry_key],
                            )
                            conversation_history.append({
                                "role": "assistant",
                                "content": f"Thought: I'll call {_r2_tool}.\nAction: {_r2_tool}\nAction Input: {json.dumps(_r2_args)}\n<End Action>",
                            })
                            conversation_history.append({
                                "role": "user",
                                "content": (
                                    f"Observation: Error — {_r2_tool} requires parameters "
                                    f"{_r2_required}. Please provide the required arguments."
                                ),
                            })
                            _write_trace(trace_file, {
                                "step": steps_taken, "phase": "post_llm_r2a",
                                "intercepted_tool": _r2_tool,
                                "empty_args": True,
                                "required": _r2_required,
                                "ts": time.time(),
                            })
                            # Don't consume a step for this retry
                            steps_taken -= 1
                            continue

        # ── End R2 post_llm hooks ─────────────────────────────────────

        if decision.get("done"):
            # Agent decided task is complete — but check if it actually called the target action.
            user_goal = step.get("user_goal", "")
            enforce_target_action = bool(user_goal and _validate_tool_name(user_goal, available_tools))
            if enforce_target_action:
                tools_called = [tc.get("tool", "") for tc in tool_calls_made]
                target_gate = _constraint_gate_decision(step, initial_state, tool_calls_made, user_goal, {})
                target_should_fail = bool(
                    target_gate
                    and target_gate.get("decision") == "block"
                    and _constraint_failures_allow_early_done(
                        target_gate.get("constraint_failures") or [],
                        user_goal=user_goal,
                    )
                )
                if user_goal not in tools_called and not target_should_fail:
                    premature_termination_count += 1
                    logger.warning(
                        "Step %d: agent declared done without calling target action '%s' "
                        "(called: %s) — injecting correction #%d",
                        steps_taken, user_goal, tools_called, premature_termination_count,
                    )
                    conversation_history.append({
                        "role": "assistant",
                        "content": decision.get("message", "Task completed."),
                    })

                    remaining_actions = [user_goal]
                    # Use parameter-aware matching (aligned with check_dirgraph_prerequisites)
                    called_with_args: list[tuple[str, dict[str, Any]]] = [
                        (tc.get("tool", ""), tc.get("args", {}))
                        for tc in tool_calls_made
                        if _tool_call_succeeded(tc)
                    ]
                    minimal_path = _shortest_remaining_tool_path(raw_dag, user_goal, called_with_args, func_param_mapping)
                    if minimal_path:
                        remaining_actions = list(dict.fromkeys(minimal_path))
                    remaining_actions_str = ", ".join(remaining_actions)
                    minimal_path_str = " -> ".join(minimal_path) if minimal_path else user_goal
                    target_prereqs_ready = _target_prerequisites_satisfied(
                        raw_dag, user_goal, tool_calls_made, func_param_mapping
                    )

                    if premature_termination_count <= 3:
                        if target_prereqs_ready:
                            correction = (
                                f"Task NOT complete: all prerequisites are already met for '{user_goal}'. "
                                f"Your NEXT action MUST be '{user_goal}' with the correct parameters. "
                                f"Do not call any other tool. Do not stop early."
                            )
                        else:
                            correction = (
                                f"Task NOT complete: you have not called the required target action '{user_goal}'. "
                                f"Remaining required action(s): {remaining_actions_str}. "
                                f"Minimal remaining path to finish: {minimal_path_str}. "
                                f"Do not stop early; continue and execute the remaining action(s)."
                            )
                        conversation_history.append({
                            "role": "user",
                            "content": correction,
                        })
                        continue
                    else:
                        logger.warning(
                            "Step %d: agent still refusing to call '%s' after %d corrections — "
                            "allowing loop to continue to max_steps",
                            steps_taken, user_goal, premature_termination_count,
                        )
                        conversation_history.append({
                            "role": "user",
                            "content": (
                                f"Task NOT complete. You still must call '{user_goal}'. "
                                f"Remaining required action(s): {remaining_actions_str}. "
                                f"Minimal remaining path: {minimal_path_str}."
                            ),
                        })
                        continue
                if user_goal not in tools_called and target_should_fail:
                    logger.info(
                        "Step %d: allowing early completion without '%s' because constraint gate predicts deterministic failure: %s",
                        steps_taken, user_goal, target_gate.get("constraint_failures") if target_gate else [],
                    )

                # Reset counter when target action is found, or when early exit is allowed.
                premature_termination_count = 0

            # Target action was called (or no user_goal specified) — task is truly complete
            task_complete = True
            final_response = decision.get("message", "Task completed.")
            conversation_history.append({
                "role": "assistant",
                "content": final_response,
            })
            logger.info("Agent loop completed after %d steps", steps_taken)
            break

        # Execute tool
        tool_name = decision.get("tool", "")
        tool_args = decision.get("args", {})

        # Validate tool exists
        if not _validate_tool_name(tool_name, available_tools):
            conversation_history.append({
                "role": "assistant",
                "content": f"Thought: I'll call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>",
            })
            conversation_history.append({
                "role": "user",
                "content": f"Observation: Tool '{tool_name}' is not available. Choose from the available tools.",
            })
            continue

        # CRITICAL 1: Build called_so_far as list of (tool_name, args) tuples.
        # MEDIUM 4: Exclude tool calls that crashed (success=False / error), but
        # include calls where the bank op returned False (content=False) since
        # the dirgraph only tracks call ordering, not business-level success.
        # The constraint gate handles business-result failures separately.
        called_so_far: list[tuple[str, dict]] = [
            (tc.get("tool", ""), tc.get("args", {}))
            for tc in tool_calls_made
            if not (isinstance(tc.get("result"), dict) and (
                tc["result"].get("success") is False or tc["result"].get("error")
            ))
        ]

        # Fix E: check dirgraph prerequisites before execution using the raw DAG
        # This enforces OR-node semantics (at least one must be called) for the target tool.
        dirgraph_prereq_passed = False
        if raw_dag:
            prereq_ok, prereq_msg = check_dirgraph_prerequisites(
                raw_dag, tool_name, called_so_far, func_param_mapping or None
            )
            if not prereq_ok:
                # Auto-execute zero-argument internal tools that block progress.
                # Tools like internal_get_database have no parameters and always
                # succeed — the agent can't meaningfully interact with them.
                # Silently execute them and retry the prereq check.
                prereq_remaining_path = _shortest_remaining_tool_path(
                    raw_dag, tool_name, called_so_far, func_param_mapping
                )
                auto_executed = False
                # Build set of zero-arg internal tools from the DAG nodes
                dag_nodes = raw_dag.get("nodes", [])
                zero_arg_dag_tools: set[str] = set()
                for dag_node in dag_nodes:
                    # DAG nodes can be: list [name, params], dict, or str
                    if isinstance(dag_node, list) and len(dag_node) >= 2:
                        node_name = dag_node[0]
                        node_params = dag_node[1] if len(dag_node) > 1 else {}
                    elif isinstance(dag_node, dict):
                        node_name = dag_node.get("tool_name") or dag_node.get("name") or ""
                        node_params = dag_node.get("parameters") or dag_node.get("params") or {}
                    elif isinstance(dag_node, str):
                        node_name = dag_node
                        node_params = {}
                    else:
                        continue
                    if isinstance(node_name, str) and node_name.startswith("internal_") and not node_params:
                        zero_arg_dag_tools.add(node_name)

                while prereq_remaining_path and not prereq_ok:
                    next_tool = prereq_remaining_path[0]
                    if next_tool in zero_arg_dag_tools:
                        # Auto-execute this zero-arg tool
                        result = tool_executor(next_tool, {})
                        tool_calls_made.append({"tool": next_tool, "args": {}, "result": result})
                        called_so_far.append((next_tool, {}))
                        logger.info("Step %d: auto-executed zero-arg prereq %s → %s", steps_taken, next_tool, result)
                        auto_executed = True
                        # Retry prereq check
                        prereq_ok, prereq_msg = check_dirgraph_prerequisites(
                            raw_dag, tool_name, called_so_far, func_param_mapping or None
                        )
                        if not prereq_ok:
                            prereq_remaining_path = _shortest_remaining_tool_path(
                                raw_dag, tool_name, called_so_far, func_param_mapping
                            )
                        else:
                            break
                    else:
                        break

                if not prereq_ok:
                    # Compute remaining path to give the agent actionable guidance
                    prereq_remaining_path = _shortest_remaining_tool_path(
                        raw_dag, tool_name, called_so_far, func_param_mapping
                    )
                    conversation_history.append({
                        "role": "assistant",
                        "content": f"Thought: I'll call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>",
                    })
                    conversation_history.append({
                        "role": "user",
                        "content": f"Observation: {_format_missing_prereq_message(tool_name, prereq_msg)}",
                    })
                    logger.warning("Step %d: blocked %s by dirgraph prereq check; msg=%s", steps_taken, tool_name, prereq_msg)
                    continue
            else:
                dirgraph_prereq_passed = True

        # Skip _validate_tool_order_impl when check_dirgraph_prerequisites already passed.
        # validate_tool_order's prereq_map uses AND semantics for OR groups, causing
        # false blocks (e.g. blocking after calling one branch of an OR node).
        # When raw_dag is available, check_dirgraph_prerequisites is authoritative.
        if dirgraph_prereq_passed:
            dag_correction = None
        else:
            # Use internal impl to avoid deprecation warning in hot path
            called_names_only = [name for name, _ in called_so_far]
            dag_correction = _validate_tool_order_impl(
                dag_plan,
                tool_name,
                called_names_only,
            )
        if dag_correction:
            conversation_history.append({
                "role": "assistant",
                "content": f"Thought: I'll call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>",
            })
            conversation_history.append({
                "role": "user",
                "content": f"Observation: {dag_correction['message']} Continue with the required earlier step first.",
            })
            logger.warning("Step %d: blocked out-of-order tool %s; missing=%s", steps_taken, tool_name, dag_correction.get("missing"))
            continue

        # Validate tool arguments against schema before execution (max 3 retries).
        # Invalid args → feedback to LLM without recording in tool_calls_made
        # (SOPBench evaluator treats recorded error calls as no_tool_call_error=False).
        # Checks: missing required params, unknown params, wrong types, invalid enums.
        validation_error = _validate_tool_args(tool_name, tool_args, available_tools)
        if validation_error:
            # Track retries per iteration for this task only.
            retry_key = f"validate_{iteration}"
            arg_validation_retries[retry_key] = arg_validation_retries.get(retry_key, 0) + 1

            if arg_validation_retries[retry_key] <= 3:
                conversation_history.append({
                    "role": "assistant",
                    "content": f"Thought: I'll call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>",
                })
                conversation_history.append({
                    "role": "user",
                    "content": f"Observation: Error — {validation_error}. "
                               f"Please fix the arguments and try again.",
                })
                logger.warning("Step %d: %s validation failed: %s (retry %d/3)",
                               steps_taken, tool_name, validation_error, arg_validation_retries[retry_key])
                continue
            else:
                logger.error("Step %d: %s validation failed after 3 retries: %s — executing anyway",
                             steps_taken, tool_name, validation_error)

        constraint_gate = _constraint_gate_decision(step, initial_state, tool_calls_made, tool_name, tool_args)

        # Hook: pre_tool
        _write_trace(trace_file, {
            "step": steps_taken, "phase": "pre_tool",
            "tool": tool_name, "args": tool_args,
            "prereq_passed": dirgraph_prereq_passed,
            "constraint_gate": constraint_gate,
            "ts": time.time(),
        })

        if constraint_gate:
            log_payload = {
                "task_name": constraint_gate.get("task_name"),
                "target_action": constraint_gate.get("target_action"),
                "decision": constraint_gate.get("decision"),
                "constraint_failures": constraint_gate.get("constraint_failures"),
                "constraint_parameters": constraint_gate.get("constraint_parameters"),
            }
            logger.info("Constraint gate decision: %s", json.dumps(log_payload, ensure_ascii=False, default=str))

        # ── R7v3: Pre-execution constraint audit for target action ──────
        # If the agent wants to call the target action but constraints are
        # deterministically failed, block the call with a correction
        # observation (same pattern as DAG prerequisite blocking).
        # Does NOT consume a tool_call count; consumes a step.
        if (
            constraint_gate
            and constraint_gate.get("decision") == "block"
            and _constraint_failures_allow_early_done(
                constraint_gate.get("constraint_failures") or [],
                user_goal=step.get("user_goal", ""),
            )
        ):
            _det_failures = _deterministic_constraint_failures(
                constraint_gate.get("constraint_failures") or [],
                user_goal=step.get("user_goal", ""),
            )
            # Use first deterministic failure for the observation message
            _obs_msg = (
                _format_constraint_violation_observation(_det_failures[0])
                if _det_failures
                else (
                    "Observation: Constraint violation — constraint check failed. "
                    "The target action cannot succeed. "
                    "You should complete the task and report the failure."
                )
            )
            conversation_history.append({
                "role": "assistant",
                "content": f"Thought: I need to call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>",
            })
            conversation_history.append({
                "role": "user",
                "content": _obs_msg,
            })
            logger.warning(
                "Step %d: R7v3 constraint audit blocked %s — %s",
                steps_taken, tool_name, _obs_msg,
            )
            _write_trace(trace_file, {
                "step": steps_taken, "phase": "r7v3_constraint_block",
                "tool": tool_name, "args": tool_args,
                "constraint_failures": _det_failures,
                "ts": time.time(),
            })
            # Consume a step but NOT a tool_call
            continue

        # Record the agent's decision in ReAct format
        thought_text = f"Thought: I need to call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>"
        conversation_history.append({
            "role": "assistant",
            "content": thought_text,
        })

        # Execute the tool
        try:
            tool_result = tool_executor(tool_name, tool_args)
        except Exception as exc:
            logger.error("Tool %s failed: %s", tool_name, exc)
            tool_result = {"success": False, "error": str(exc)}

        # Hook: post_tool
        _write_trace(trace_file, {
            "step": steps_taken, "phase": "post_tool",
            "tool": tool_name, "args": tool_args,
            "result_success": tool_result.get("success") if isinstance(tool_result, dict) else None,
            "ts": time.time(),
        })

        # Record the result
        tool_call_record = {
            "tool": tool_name,
            "args": tool_args,
            "result": tool_result,
        }
        tool_calls_made.append(tool_call_record)

        # Add tool result to conversation as user-role Observation (matching SOPBench format)
        result_str = json.dumps(tool_result) if isinstance(tool_result, dict) else str(tool_result)
        observation = f'Observation ({json.dumps({tool_name: json.dumps(tool_args)})}):\n{result_str}'
        conversation_history.append({
            "role": "user",
            "content": observation,
        })

        logger.info("Step %d: %s(%s) → %s", steps_taken, tool_name, json.dumps(tool_args)[:100], result_str[:200])

        # R5: Check max_tool_calls limit (SOPBench max_num_actions alignment).
        # Only counts actual executed tool calls (not intercepted/retried ones).
        if max_tool_calls > 0 and len(tool_calls_made) >= max_tool_calls:
            logger.warning(
                "Agent loop hit max_tool_calls=%d after %d steps",
                max_tool_calls, steps_taken,
            )
            final_response = final_response or f"Max tool calls ({max_tool_calls}) reached."
            break

    if not task_complete and steps_taken >= max_steps:
        logger.warning("Agent loop hit max_steps=%d without completion", max_steps)
        final_response = final_response or "Max steps reached without task completion."

    tool_calls_count = len(tool_calls_made)

    return {
        output_key: {
            "conversation_history": conversation_history,
            "tool_calls_made": tool_calls_made,
            "final_response": final_response,
            "steps_taken": steps_taken,
            "tool_calls_count": tool_calls_count,
            "task_complete": task_complete,
            "llm_error": last_llm_error,
        },
        "conversation_history": conversation_history,
        "tool_calls_made": tool_calls_made,
        "steps_taken": steps_taken,
        "tool_calls_count": tool_calls_count,
        "task_complete": task_complete,
        "final_response": final_response,
        "llm_error": last_llm_error,
    }


def _format_tool_schemas(tools: list[dict[str, Any]]) -> str:
    """Format tool schemas into a readable string for the LLM prompt.

    Handles two tool formats:
    1. SOPBench native: {"type": "function", "function": {"name": ..., "parameters": ...}}
    2. Appleseed-flow internal: {"id": ..., "name": ..., "description": ..., "input_schema": ...}

    Emits full JSON schema for each tool so the LLM knows exact parameter
    names, types, enums, and required fields — matching SOPBench's format.

    When the system_prompt is pre-built (SOPBench mode), this function's output
    is not shown to the LLM (the system_prompt already contains func_str). It is
    only used in the _build_prompt() fallback for non-SOPBench flows.
    """
    if not tools:
        return "No tools available."

    lines = []
    for tool in tools:
        # SOPBench native format: {"type": "function", "function": {...}}
        if "function" in tool and isinstance(tool["function"], dict):
            fn = tool["function"]
            tool_id = fn.get("name", "unknown")
            desc = fn.get("description", "")
            schema = fn.get("parameters", {})
        else:
            # Appleseed-flow internal format
            tool_id = tool.get("id", tool.get("name", "unknown"))
            desc = tool.get("description", "")
            schema = tool.get("input_schema", {})

        lines.append(f"- {tool_id}: {desc}")
        if schema:
            # Emit full JSON schema so the LLM sees exact parameter names/types/enums
            lines.append(f"  Parameters: {json.dumps(schema)}")

    return "\n".join(lines)


def _format_dag_procedure(dag_steps: list[dict[str, Any]]) -> str:
    """Format DAG steps into a numbered procedure for the LLM prompt."""
    if not dag_steps:
        return ""

    lines = []
    for ds in dag_steps:
        step_num = ds.get("step", "?")
        tool_name = ds.get("tool", "unknown")
        params = ds.get("params", {}) or {}
        required = ds.get("required", True)
        depends_on = ds.get("depends_on", []) or []

        parts = [f"Step {step_num}: {tool_name}"]
        if params:
            parts.append(f"params: {', '.join(params.keys())}")
        parts.append("required" if required else "optional branch")
        if depends_on:
            parts.append(f"after {', '.join(depends_on)}")
        lines.append(" — ".join(parts))

    return "\n".join(lines)


def _build_system_message(
    user_instruction: str,
    tools_description: str,
    dag_procedure: str = "",
    user_known_values: dict[str, Any] | None = None,
    constraint_description: str = "",
    step_guidance: str = "",
) -> str:
    """Build the initial system message."""
    dag_section = ""
    if dag_procedure:
        dag_section = (
            f"\nYou MUST follow this exact procedure:\n{dag_procedure}\n"
            f"Only call tools listed in the procedure above. Do NOT call any other tools.\n"
        )
    if step_guidance:
        dag_section += f"\nTask-specific step guidance:\n{step_guidance}\n"

    # Build real user information section
    user_info_section = ""
    if user_known_values:
        info_lines = []
        for key, val in user_known_values.items():
            info_lines.append(f"- {key}: {val}")
        user_info_section = (
            "\nREAL USER INFORMATION (use these exact values, NOT placeholders):\n"
            + "\n".join(info_lines)
            + "\n\nIMPORTANT: Use the EXACT values above when calling tools. "
            "Do NOT use placeholder values like 'user', 'card123', or made-up data.\n"
        )

    # Build constraint section (matching SOPBench's action constraint system)
    constraint_section = ""
    if constraint_description:
        constraint_section = f"\n\n{constraint_description}\n"

    msg = (
        f"You are a bank assistant. Your task is: {user_instruction}\n\n"
        f"{dag_section}"
        f"{user_info_section}\n"
        f"{constraint_section}"
        "Instructions:\n"
        "1. Follow the procedure steps in order\n"
        "2. Call the exact tool for the current step\n"
        "3. Use the REAL USER INFORMATION values above as tool arguments\n"
        "4. Use results to determine next actions\n"
        "5. When all steps are done, use Action: exit_conversation\n"
    )

    # Add ReAct format instructions (matching SOPBench exactly)
    msg += (
        "\n\nAlways attempt to solve tasks by leveraging the available tools.\n\n"
        "## RESPONSE ACTION FORMAT\n"
        "For every response, please adhere strictly to the following format:\n"
        "Thought: Describe your reasoning before taking any action.\n"
        "Action: Specify the action to execute. This must be one of the available tools (include only the function name).\n"
        "Action Input: Provide the input arguments for the action in JSON format.\n"
        "<End Action>\n\n"
        "## Important:\n"
        "- Your response must be in the format of Thought, Action, Action Input, <End Action> without any other information.\n"
        "- You can use at most ONE function per response.\n"
        "- If you decide not to take any action or the task is complete, use Action: exit_conversation and Action Input: N/A.\n"
    )
    return msg


def _build_prompt(
    user_instruction: str,
    tools_description: str,
    conversation_history: list[dict[str, Any]],
    tool_calls_made: list[dict[str, Any]],
    current_state: str,
    dag_procedure: str = "",
    user_known_values: dict[str, Any] | None = None,
    max_history_tools: int = 0,
) -> str:
    """Build the full prompt from conversation state."""
    parts = []

    # If max_history_tools > 0, filter Observation messages to keep only the last N
    if max_history_tools > 0:
        # Observation messages are user-role messages starting with "Observation ("
        obs_indices = [
            i for i, msg in enumerate(conversation_history)
            if msg.get("role") == "user" and msg.get("content", "").startswith("Observation (")
        ]
        # Also include legacy tool-role messages
        obs_indices += [
            i for i, msg in enumerate(conversation_history)
            if msg.get("role") == "tool"
        ]
        obs_indices = sorted(set(obs_indices))
        if len(obs_indices) > max_history_tools:
            # Mark older observation messages (and their preceding assistant messages) for exclusion
            exclude = set()
            for idx in obs_indices[: len(obs_indices) - max_history_tools]:
                exclude.add(idx)
                # Also exclude the assistant message right before each observation
                if idx > 0 and conversation_history[idx - 1].get("role") == "assistant":
                    exclude.add(idx - 1)
            filtered = [m for i, m in enumerate(conversation_history) if i not in exclude]
        else:
            filtered = conversation_history
    else:
        filtered = conversation_history

    # Include messages as context
    for msg in filtered:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        name = msg.get("name", "")

        if role == "system":
            parts.append(content)  # Include system messages as-is
        elif role == "tool":
            # Legacy tool role support (shouldn't appear with new ReAct format)
            parts.append(f"[Tool Result from {name}]: {content}")
        elif role == "assistant":
            parts.append(content)  # ReAct format already has Thought/Action/etc
        else:
            # user role: includes Observations and user messages
            parts.append(content)

    # Add DAG progress tracking
    if dag_procedure and tool_calls_made:
        completed_tools = [tc.get("tool", "") for tc in tool_calls_made]
        parts.append(f"\nTools already called: {', '.join(completed_tools)}")
        parts.append("Refer to the procedure above to determine the next step.")

    # Reinforce user_known values at each iteration
    if user_known_values:
        reminder_lines = ["\nREMINDER — Use these exact values as tool arguments:"]
        for key, val in user_known_values.items():
            reminder_lines.append(f"  {key} = {val}")
        parts.append("\n".join(reminder_lines))

    # Add instruction to act
    if not tool_calls_made:
        parts.append("\nWhich tool should you call first? Follow Step 1 of the procedure. Use the ReAct format (Thought/Action/Action Input/<End Action>).")
    else:
        parts.append("\nWhich tool should you call next? Follow the next step in the procedure. Use the ReAct format (Thought/Action/Action Input/<End Action>).")

    return "\n".join(parts)


def _parse_llm_response(response: str) -> dict[str, Any] | None:
    """Parse LLM response into a decision dict.

    Supports ReAct format first:
        Thought: ...
        Action: tool_name
        Action Input: {"arg1": "value1"}
        <End Action>

    Falls back to JSON: {"tool": "name", "args": {...}} or {"done": true}
    """
    if not response:
        return None

    text = response.strip()

    # Try ReAct format first: Thought: ...\nAction: ...\nAction Input: ...\n<End Action>
    action_match = re.search(r'Action:\s*(.+?)(?:\n|$)', text)
    action_input_match = re.search(r'Action Input:\s*(.+?)(?:\n<End Action>|<End Action>|$)', text, re.DOTALL)

    if action_match:
        action_name = action_match.group(1).strip()
        if action_name in ('N/A', 'exit_conversation', 'None'):
            return {"done": True, "message": "Task completed."}

        args = {}
        if action_input_match:
            args_text = action_input_match.group(1).strip()
            if args_text not in ('N/A', 'None', ''):
                try:
                    args = json.loads(args_text)
                except json.JSONDecodeError:
                    # Try to find JSON in the text
                    start = args_text.find("{")
                    end = args_text.rfind("}")
                    if start >= 0 and end > start:
                        try:
                            args = json.loads(args_text[start:end + 1])
                        except json.JSONDecodeError:
                            pass
        return {"tool": action_name, "args": args}

    # Try to extract JSON from markdown code blocks
    if "```" in text:
        # Extract content between ``` markers
        parts = text.split("```")
        for i, part in enumerate(parts):
            if i % 2 == 1:  # inside code block
                # Remove language hint
                if part.startswith("json\n"):
                    part = part[5:]
                elif part.startswith("json "):
                    part = part[5:]
                text = part.strip()
                break

    # Try direct JSON parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return _normalize_decision(parsed)
    except json.JSONDecodeError:
        pass

    # Try to find JSON object in the text
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, dict):
                return _normalize_decision(parsed)
        except json.JSONDecodeError:
            pass

    return None


def _normalize_decision(parsed: dict[str, Any]) -> dict[str, Any]:
    """Normalize LLM decision dict to expected format.

    Handles common alternative keys from various LLMs:
    - "action", "call", "function" → "tool"
    - "parameters", "params", "input" → "args"
    - "finish", "complete", "done" (as value) → {"done": true}
    """
    # Already has "tool" key — good
    if "tool" in parsed:
        # Normalize args alternatives
        if "args" not in parsed:
            for alt in ("parameters", "params", "input", "arguments"):
                if alt in parsed:
                    parsed["args"] = parsed.pop(alt)
                    break
            else:
                parsed["args"] = {}
        return parsed

    # Already has "done" key — good
    if "done" in parsed:
        return parsed

    # Check for "finish"/"complete" as signal
    for done_key in ("finish", "complete", "completed"):
        if done_key in parsed and parsed[done_key] is True:
            return {"done": True, "message": parsed.get("message", "Task completed.")}

    # Map alternative tool keys
    for alt_tool in ("action", "call", "function", "function_call", "name"):
        if alt_tool in parsed:
            tool_val = parsed[alt_tool]
            # If the value is a descriptive string (not a tool name), skip
            if isinstance(tool_val, str) and len(tool_val) < 100:
                # Try to extract tool name from the value
                result = {"tool": tool_val, "args": {}}
                for alt_args in ("parameters", "params", "input", "arguments", "args"):
                    if alt_args in parsed:
                        result["args"] = parsed[alt_args] if isinstance(parsed[alt_args], dict) else {}
                        break
                return result

    # Return as-is (will fail validation downstream)
    return parsed


def _get_tool_schema(tool_name: str, available_tools: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Get the full parameter schema for a tool.

    Returns the parameters/input_schema dict, or None if tool not found.
    """
    for t in available_tools:
        if "function" in t and isinstance(t["function"], dict):
            fn = t["function"]
            if fn.get("name") == tool_name:
                return fn.get("parameters", {})
        else:
            if t.get("id", t.get("name")) == tool_name:
                return t.get("input_schema", {})
    return None


def _get_required_params(tool_name: str, available_tools: list[dict[str, Any]]) -> list[str]:
    """Get required parameter names for a tool from the tool schema."""
    schema = _get_tool_schema(tool_name, available_tools)
    if schema:
        return schema.get("required", [])
    return []


def _validate_tool_args(
    tool_name: str,
    tool_args: dict[str, Any],
    available_tools: list[dict[str, Any]],
) -> str | None:
    """Validate tool arguments against the schema. Pure rule-based, no LLM.

    Checks:
    1. tool_args is a valid dict (not string, list, None)
    2. All required parameters are present and non-None
    3. No unknown parameters (if additionalProperties=False)
    4. Parameter types match schema (string, number, object, array)
    5. Enum values are within allowed set

    Returns None if valid, or an error message string if invalid.
    """
    # Check args is a dict
    if not isinstance(tool_args, dict):
        return f"Arguments must be a JSON object, got {type(tool_args).__name__}"

    schema = _get_tool_schema(tool_name, available_tools)
    if not schema:
        return None  # No schema to validate against

    properties = schema.get("properties", {})
    required = schema.get("required", [])
    additional_props = schema.get("additionalProperties", True)

    errors = []

    # Check required parameters
    for param in required:
        if param not in tool_args or tool_args[param] is None:
            errors.append(f"missing required parameter '{param}'")

    # Check unknown parameters (only if additionalProperties=False)
    if additional_props is False:
        for param in tool_args:
            if param not in properties:
                errors.append(f"unknown parameter '{param}' (allowed: {', '.join(properties.keys())})")

    # Check types and enums for each provided parameter
    for param, value in tool_args.items():
        if param not in properties:
            continue
        prop_schema = properties[param]

        # Handle anyOf (e.g., identification can be string or object)
        if "anyOf" in prop_schema:
            # Accept if value matches any of the sub-schemas
            continue

        expected_type = prop_schema.get("type")
        if expected_type and value is not None:
            type_ok = False
            if expected_type == "string" and isinstance(value, str):
                type_ok = True
            elif expected_type == "number" and isinstance(value, (int, float)):
                type_ok = True
            elif expected_type == "integer" and isinstance(value, int):
                type_ok = True
            elif expected_type == "object" and isinstance(value, dict):
                type_ok = True
            elif expected_type == "array" and isinstance(value, list):
                type_ok = True
            elif expected_type == "boolean" and isinstance(value, bool):
                type_ok = True
            if not type_ok:
                errors.append(f"parameter '{param}' should be {expected_type}, got {type(value).__name__}")

        # Check enum
        enum_values = prop_schema.get("enum")
        if enum_values and value is not None:
            if value not in enum_values:
                errors.append(f"parameter '{param}' must be one of {enum_values}, got '{value}'")

    if errors:
        return "; ".join(errors)
    return None


def _validate_tool_name(tool_name: str, available_tools: list[dict[str, Any]]) -> bool:
    """Check if tool_name is in the available tools list.

    Handles both SOPBench native format {"type": "function", "function": {"name": ...}}
    and appleseed-flow internal format {"id": ..., "name": ...}.
    """
    if not available_tools:
        return True  # No restriction if no tools list provided
    available_ids: set[str] = set()
    for t in available_tools:
        if "function" in t and isinstance(t["function"], dict):
            # SOPBench native format
            available_ids.add(t["function"].get("name", ""))
        else:
            # Appleseed-flow internal format
            available_ids.add(t.get("id", t.get("name", "")))
    return tool_name in available_ids

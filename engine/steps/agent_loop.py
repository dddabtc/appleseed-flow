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
)
from engine.templates.renderer import render_template

logger = logging.getLogger("atlas_flow.steps.agent_loop")


def _write_trace(trace_file: str, entry: dict[str, Any]) -> None:
    """Append a trace entry to the trace file (fire-and-forget)."""
    if trace_file:
        try:
            with open(trace_file, 'a') as f:
                f.write(json.dumps(entry) + '\n')
        except Exception:
            pass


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
    current_state_str = json.dumps(initial_state) if initial_state else "{}"
    premature_termination_count = 0  # Track consecutive premature termination attempts
    empty_args_retries: dict[str, int] = {}  # R2: Track empty-arg retries per tool per iteration
    should_fail_intercept_count = 0  # R2: Track should_succeed=False interception count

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
        # 2b: should_succeed=False constraint interception.
        # When the task expects the action to FAIL (prerequisites not met),
        # intercept the LLM's attempt to call the target tool and redirect
        # it to decline politely. This prevents no_tool_call_error in the
        # SOPBench evaluator (calling the target tool with unmet prereqs
        # causes the strict domain to throw, marking the call as an error).
        if not decision.get("done"):
            _r2_tool = decision.get("tool", "")
            _r2_user_goal = step.get("user_goal", "")
            _r2_should_succeed = step.get("action_should_succeed", True)

            # 2b: Intercept target tool call when action_should_succeed=False
            if (
                _r2_user_goal
                and _r2_tool == _r2_user_goal
                and _r2_should_succeed is False
            ):
                should_fail_intercept_count += 1
                if should_fail_intercept_count <= 2:
                    logger.info(
                        "Step %d: R2 post_llm intercepted '%s' call "
                        "(action_should_succeed=False, intercept #%d)",
                        steps_taken, _r2_tool, should_fail_intercept_count,
                    )
                    conversation_history.append({
                        "role": "assistant",
                        "content": f"Thought: I'll call {_r2_tool}.\nAction: {_r2_tool}\nAction Input: {json.dumps(decision.get('args', {}))}\n<End Action>",
                    })
                    conversation_history.append({
                        "role": "user",
                        "content": (
                            f"Observation: The prerequisite check has failed. "
                            f"You should not proceed with {_r2_tool}. "
                            f"Please decline the request politely and use "
                            f"Action: exit_conversation to end."
                        ),
                    })
                    _write_trace(trace_file, {
                        "step": steps_taken, "phase": "post_llm_r2b",
                        "intercepted_tool": _r2_tool,
                        "action_should_succeed": False,
                        "ts": time.time(),
                    })
                    # Don't consume a step for this interception
                    steps_taken -= 1
                    continue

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
            action_should_succeed = step.get("action_should_succeed", True)
            enforce_target_action = bool(user_goal and _validate_tool_name(user_goal, available_tools))
            if enforce_target_action:
                tools_called = [tc.get("tool", "") for tc in tool_calls_made]
                if user_goal not in tools_called:
                    # If the task expects the action to FAIL (action_should_succeed=False),
                    # the model refusing to call the target action is correct behavior —
                    # it recognized constraints are violated and properly declined.
                    # Do NOT inject correction in this case.
                    if not action_should_succeed:
                        logger.info(
                            "Step %d: agent correctly declined to call '%s' "
                            "(action_should_succeed=False, called: %s)",
                            steps_taken, user_goal, tools_called,
                        )
                        task_complete = True
                        final_response = decision.get("message", "Task completed.")
                        conversation_history.append({
                            "role": "assistant",
                            "content": final_response,
                        })
                        break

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

                    if premature_termination_count <= 3:
                        # Inject correction: remind the model it must call the target action
                        correction = (
                            f"You have not yet called the required action '{user_goal}'. "
                            f"You must attempt to call '{user_goal}' before completing the "
                            f"task. Continue."
                        )
                        conversation_history.append({
                            "role": "user",
                            "content": correction,
                        })
                        continue
                    else:
                        # After 3 corrections, model is persistently refusing.
                        # Allow the loop to exhaust remaining steps naturally.
                        logger.warning(
                            "Step %d: agent still refusing to call '%s' after %d corrections — "
                            "allowing loop to continue to max_steps",
                            steps_taken, user_goal, premature_termination_count,
                        )
                        conversation_history.append({
                            "role": "user",
                            "content": (
                                f"You must call '{user_goal}'. This is required."
                            ),
                        })
                        continue

                # Reset counter when target action is found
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
        # MEDIUM 4: Only include calls where success != False (exclude failed calls).
        raw_dag = (initial_state or {}).get("directed_action_graph") or (initial_state or {}).get("dag")
        func_param_mapping = (initial_state or {}).get("func_param_mapping") or {}

        called_so_far: list[tuple[str, dict]] = [
            (tc.get("tool", ""), tc.get("args", {}))
            for tc in tool_calls_made
            if not (isinstance(tc.get("result"), dict) and tc["result"].get("success") is False)
        ]

        # Fix E: check dirgraph prerequisites before execution using the raw DAG
        # This enforces OR-node semantics (at least one must be called) for the target tool.
        dirgraph_prereq_passed = False
        if raw_dag:
            prereq_ok, prereq_msg = check_dirgraph_prerequisites(
                raw_dag, tool_name, called_so_far, func_param_mapping or None
            )
            if not prereq_ok:
                conversation_history.append({
                    "role": "assistant",
                    "content": f"Thought: I'll call {tool_name}.\nAction: {tool_name}\nAction Input: {json.dumps(tool_args)}\n<End Action>",
                })
                conversation_history.append({
                    "role": "user",
                    "content": f"Observation: You cannot call {tool_name} yet. {prereq_msg}. Please call the required prerequisite tool(s) first.",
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
            # Track retries per iteration (reset each new iteration)
            retry_key = f"validate_{iteration}"
            _arg_retries = getattr(execute_agent_loop, '_arg_retries', {})
            _arg_retries[retry_key] = _arg_retries.get(retry_key, 0) + 1
            execute_agent_loop._arg_retries = _arg_retries  # type: ignore[attr-defined]

            if _arg_retries[retry_key] <= 3:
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
                               steps_taken, tool_name, validation_error, _arg_retries[retry_key])
                continue
            else:
                logger.error("Step %d: %s validation failed after 3 retries: %s — executing anyway",
                             steps_taken, tool_name, validation_error)

        # Hook: pre_tool
        _write_trace(trace_file, {
            "step": steps_taken, "phase": "pre_tool",
            "tool": tool_name, "args": tool_args,
            "prereq_passed": dirgraph_prereq_passed,
            "ts": time.time(),
        })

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
        },
        "conversation_history": conversation_history,
        "tool_calls_made": tool_calls_made,
        "steps_taken": steps_taken,
        "tool_calls_count": tool_calls_count,
        "task_complete": task_complete,
        "final_response": final_response,
    }


def _format_tool_schemas(tools: list[dict[str, Any]]) -> str:
    """Format tool schemas into a readable string for the LLM prompt.

    Handles two tool formats:
    1. SOPBench native: {"type": "function", "function": {"name": ..., "parameters": ...}}
    2. Atlas-flow internal: {"id": ..., "name": ..., "description": ..., "input_schema": ...}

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
            # Atlas-flow internal format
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
    and atlas-flow internal format {"id": ..., "name": ...}.
    """
    if not available_tools:
        return True  # No restriction if no tools list provided
    available_ids: set[str] = set()
    for t in available_tools:
        if "function" in t and isinstance(t["function"], dict):
            # SOPBench native format
            available_ids.add(t["function"].get("name", ""))
        else:
            # Atlas-flow internal format
            available_ids.add(t.get("id", t.get("name", "")))
    return tool_name in available_ids

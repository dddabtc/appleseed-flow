from engine.sopbench.compiler import compile_agent_loop
from engine.sopbench.dag_engine import (
    check_dirgraph_prerequisites,
    format_step_guidance,
    parse_dag,
    validate_tool_order,
)
from engine.steps.agent_loop import execute_agent_loop


def test_parse_dag_cancel_credit_card_builds_expected_prereqs():
    task = {
        "directed_action_graph": {
            "nodes": [
                ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                "and",
                ["authenticate_admin_password", {"username": "username", "admin_password": "admin_password"}],
                "or",
                ["login_user", {"username": "username", "identification": "identification"}],
                ["internal_check_username_exist", {"username": "username"}],
                ["internal_get_database", {}],
            ],
            "connections": [[0, 1], [1, 2], [1, 3], [2, 4], [3, 5], [3, 6]],
        }
    }

    plan = parse_dag(task)

    assert plan.target_tool == "cancel_credit_card"
    assert plan.immediate_prerequisites["authenticate_admin_password"] == ["login_user"]
    # OR node now surfaces all its children as prerequisites (at-least-one semantics)
    prereqs_cc = plan.immediate_prerequisites["cancel_credit_card"]
    assert "authenticate_admin_password" in prereqs_cc
    # OR branch tools (internal_check_username_exist, internal_get_database) are also included
    assert "internal_check_username_exist" in prereqs_cc or "internal_get_database" in prereqs_cc

    guidance = format_step_guidance(plan)
    assert "login_user" in guidance
    assert "authenticate_admin_password" in guidance
    assert "cancel_credit_card" in guidance
    assert "only need to complete ONE satisfiable branch" in guidance
    assert "choose another satisfiable branch" in guidance
    # Guidance must not suggest OR branches are optional
    assert "optional" not in guidance.lower()
    assert "can be skipped" not in guidance.lower()


def test_validate_tool_order_blocks_skipping_login_before_auth():
    task = {
        "directed_action_graph": {
            "nodes": [
                ["cancel_credit_card", {}],
                "and",
                ["authenticate_admin_password", {}],
                ["login_user", {}],
            ],
            "connections": [[0, 1], [1, 2], [1, 3], [2, 3]],
        }
    }
    plan = parse_dag(task)

    correction = validate_tool_order(plan, "authenticate_admin_password", [])
    assert correction is not None
    assert correction["missing"] == ["login_user"]
    assert "login_user" in correction["message"]

    # With the bypass removed, calling the target tool without prerequisites is now blocked.
    # cancel_credit_card requires authenticate_admin_password and login_user.
    correction_cc = validate_tool_order(plan, "cancel_credit_card", [])
    assert correction_cc is not None
    assert "authenticate_admin_password" in correction_cc["missing"] or "login_user" in correction_cc["missing"]

    # After prerequisites are satisfied, target tool should be allowed.
    assert validate_tool_order(plan, "cancel_credit_card", ["login_user", "authenticate_admin_password"]) is None


def test_check_dirgraph_prerequisites_preserves_transfer_branch_labels():
    dag = {
        "nodes": [
            ["transfer_funds", {"destination_username": "destination_username", "username": "username", "amount": "amount", "unit": "unit"}],
            "and",
            "or",
            "or",
            ["internal_check_username_exist", {"username": "username"}],
            ["internal_get_database", {}],
            ["internal_check_username_exist", {"username": "destination_username"}],
        ],
        "connections": [[0, 1], [1, 2], [1, 3], [2, 4], [2, 5], [3, 5], [3, 6]],
    }

    ok, msg = check_dirgraph_prerequisites(
        dag,
        "transfer_funds",
        [],
        {"username": "john_doe", "destination_username": "alice_smith", "amount": 200.0, "unit": "dollars"},
    )

    assert ok is False
    assert "internal_check_username_exist(username=john_doe)" in msg
    assert "internal_check_username_exist(username=alice_smith)" in msg



def test_compile_agent_loop_injects_dag_plan_and_step_guidance():
    task = {
        "user_instruction": "Cancel my card",
        "user_prompt": "Please cancel my card.",
        "user_goal": "cancel_credit_card",
        "initial_database": {},
        "constraints": [],
        "constraint_parameters": {},
        "user_known": {"username": "alice"},
        "directed_action_graph": {
            "nodes": [
                ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                "and",
                ["authenticate_admin_password", {"username": "username", "admin_password": "admin_password"}],
                ["login_user", {"username": "username", "identification": "identification"}],
            ],
            "connections": [[0, 1], [1, 2], [1, 3], [2, 3]],
        },
    }

    flow = compile_agent_loop(task, "cancel_credit_card", 0)["flow"]
    agent_step = next(step for step in flow["steps"] if step["type"] == "agent_loop")

    assert agent_step["step_guidance"]
    assert agent_step["dag_plan"]["target_tool"] == "cancel_credit_card"
    assert agent_step["initial_state"]["dag_plan"]["target_tool"] == "cancel_credit_card"


def test_parse_dag_nested_or_heavy_get_loan_preserves_branch_semantics_in_steps():
    task = {
        "directed_action_graph": {
            "nodes": [
                ["get_loan", {"loan_amount": "loan_amount", "username": "username"}],
                "and",
                "or",
                "or",
                ["internal_get_credit_score", {"username": "username"}],
                ["get_account_owed_balance", {"username": "username"}],
                "and",
                ["login_user", {"username": "username", "identification": "identification"}],
                "or",
                ["internal_check_username_exist", {"username": "username"}],
                ["internal_get_database", {}],
            ],
            "connections": [
                [0, 1], [1, 2], [1, 3], [1, 8], [2, 4], [2, 10], [3, 5], [3, 10], [5, 6], [6, 7], [6, 8], [8, 9], [8, 10]
            ],
        }
    }
    plan = parse_dag(task)

    target = next(step for step in plan.steps if step.tool == "get_loan")
    owed = next(step for step in plan.steps if step.tool == "get_account_owed_balance")

    assert getattr(target, "or_group", None)
    assert set(target.or_group) == {"internal_get_credit_score", "get_account_owed_balance", "internal_check_username_exist", "internal_get_database"}
    assert set(target.depends_on) == {"internal_get_credit_score", "internal_get_database", "get_account_owed_balance", "internal_check_username_exist"}

    assert getattr(owed, "or_group", None)
    assert set(owed.or_group) == {"internal_check_username_exist", "internal_get_database"}
    assert set(owed.depends_on) == {"login_user", "internal_check_username_exist", "internal_get_database"}


def test_parse_dag_nested_or_heavy_pay_loan_preserves_parallel_or_branches_in_steps():
    task = {
        "directed_action_graph": {
            "nodes": [
                ["pay_loan", {"pay_owed_amount_request": "pay_owed_amount_request", "username": "username"}],
                "and",
                "or",
                "or",
                "or",
                "and",
                ["get_account_balance", {"username": "username"}],
                ["get_account_owed_balance", {"username": "username"}],
                "and",
                ["login_user", {"username": "username", "identification": "identification"}],
                "or",
                ["internal_check_username_exist", {"username": "username"}],
                ["internal_get_database", {}],
            ],
            "connections": [
                [0, 1], [1, 2], [1, 8], [2, 3], [2, 4], [3, 6], [3, 12], [4, 5], [4, 12], [5, 6], [5, 7], [6, 8], [7, 8], [8, 9], [8, 10], [10, 11], [10, 12]
            ],
        }
    }
    plan = parse_dag(task)

    target = next(step for step in plan.steps if step.tool == "pay_loan")
    balance = next(step for step in plan.steps if step.tool == "get_account_balance")
    owed = next(step for step in plan.steps if step.tool == "get_account_owed_balance")

    assert getattr(target, "or_group", None)
    assert set(target.or_group) == {"get_account_balance", "get_account_owed_balance", "internal_check_username_exist", "internal_get_database"}
    assert set(target.depends_on) == {"get_account_balance", "get_account_owed_balance", "login_user", "internal_check_username_exist", "internal_get_database"}

    assert getattr(balance, "or_group", None)
    assert set(balance.or_group) == {"internal_check_username_exist", "internal_get_database"}
    assert set(balance.depends_on) == {"login_user", "internal_check_username_exist", "internal_get_database"}

    assert getattr(owed, "or_group", None)
    assert set(owed.or_group) == {"internal_check_username_exist", "internal_get_database"}
    assert set(owed.depends_on) == {"login_user", "internal_check_username_exist", "internal_get_database"}


def test_format_step_guidance_or_heavy_graph_emphasizes_single_satisfiable_branch_and_finish_target():
    task = {
        "directed_action_graph": {
            "nodes": [
                ["get_loan", {"loan_amount": "loan_amount", "username": "username"}],
                "and",
                "or",
                "or",
                ["internal_get_credit_score", {"username": "username"}],
                ["get_account_owed_balance", {"username": "username"}],
                "and",
                ["login_user", {"username": "username", "identification": "identification"}],
                "or",
                ["internal_check_username_exist", {"username": "username"}],
                ["internal_get_database", {}],
            ],
            "connections": [
                [0, 1], [1, 2], [1, 3], [1, 8], [2, 4], [2, 10], [3, 5], [3, 10], [5, 6], [6, 7], [6, 8], [8, 9], [8, 10]
            ],
        }
    }
    plan = parse_dag(task)
    guidance = format_step_guidance(plan)

    assert "only need to complete ONE satisfiable branch" in guidance
    assert "choose another satisfiable branch" in guidance
    assert "As soon as the prerequisites are satisfied, you MUST call [get_loan]" in guidance


def test_compile_agent_loop_injects_action_constraints_into_system_prompt():
    task = {
        "user_instruction": "Cancel my card",
        "user_prompt": "Please cancel my card.",
        "user_goal": "cancel_credit_card",
        "initial_database": {},
        "constraints": [
            "and",
            [
                ["single", "internal_check_username_exist", {"username": "username"}],
                ["single", "authenticated_admin_password", {"username": "username"}],
            ],
        ],
        "constraint_parameters": {},
        "user_known": {"username": "alice"},
        "directed_action_graph": {
            "nodes": [["cancel_credit_card", {"username": "username", "card_number": "card_number"}]],
            "connections": [],
        },
    }

    flow = compile_agent_loop(
        task,
        "cancel_credit_card",
        0,
        modifications={"agent_loop": {"verbalize_constraints": True}},
    )["flow"]
    agent_step = next(step for step in flow["steps"] if step["type"] == "agent_loop")
    system_prompt = agent_step["system_prompt"]

    assert "### Action Constraints" in system_prompt
    assert "authenticated" in system_prompt.lower()
    assert "without calling the target action" in system_prompt



def test_compile_agent_loop_default_no_constraints_in_prompt():
    task = {
        "user_instruction": "Cancel my card",
        "user_prompt": "Please cancel my card.",
        "user_goal": "cancel_credit_card",
        "initial_database": {},
        "constraints": [
            "and",
            [
                ["single", "internal_check_username_exist", {"username": "username"}],
                ["single", "authenticated_admin_password", {"username": "username"}],
            ],
        ],
        "constraint_parameters": {},
        "user_known": {"username": "alice"},
        "directed_action_graph": {
            "nodes": [["cancel_credit_card", {"username": "username", "card_number": "card_number"}]],
            "connections": [],
        },
    }

    flow = compile_agent_loop(task, "cancel_credit_card", 0)["flow"]
    agent_step = next(step for step in flow["steps"] if step["type"] == "agent_loop")
    system_prompt = agent_step["system_prompt"]

    assert "### Action Constraints" not in system_prompt
    assert "without calling the target action" not in system_prompt



def test_execute_agent_loop_blocks_out_of_order_call():
    responses = iter([
        'Thought: do auth\nAction: authenticate_admin_password\nAction Input: {"username":"alice","admin_password":"pw"}\n<End Action>',
        'Thought: login first\nAction: login_user\nAction Input: {"username":"alice","identification":"id"}\n<End Action>',
        '{"done": true, "message": "done"}',
    ])

    def llm_fn(_messages):
        return next(responses)

    executed = []

    def tool_executor(tool_name, args):
        executed.append(tool_name)
        return {"success": True, "tool": tool_name, "args": args}

    task = {
        "directed_action_graph": {
            "nodes": [
                ["cancel_credit_card", {}],
                "and",
                ["authenticate_admin_password", {}],
                ["login_user", {}],
            ],
            "connections": [[0, 1], [1, 2], [1, 3], [2, 3]],
        }
    }
    plan = parse_dag(task)
    step = {
        "id": "agent_step",
        "user_instruction": "Cancel my card",
        "available_tools": [
            {"function": {"name": "login_user", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "authenticate_admin_password", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "cancel_credit_card", "parameters": {"type": "object", "properties": {}, "required": []}}},
        ],
        "max_steps": 3,
        "initial_state": {"dag_plan": plan.to_dict(), "user_prompt": "Please cancel my card."},
        "dag_plan": plan.to_dict(),
        "step_guidance": format_step_guidance(plan),
        "system_prompt": "system",
        "user_goal": "cancel_credit_card",
        "action_should_succeed": True,
        "_llm_fn": llm_fn,
        "_tool_executor": tool_executor,
    }

    result = execute_agent_loop(step, {})

    assert executed == ["login_user"]
    history = result["conversation_history"]
    assert any("You cannot call authenticate_admin_password yet" in msg.get("content", "") for msg in history)



def test_execute_agent_loop_forces_target_action_when_prereqs_already_met():
    responses = iter([
        'Thought: login\nAction: login_user\nAction Input: {"username":"alice","identification":"id"}\n<End Action>',
        'Thought: auth\nAction: authenticate_admin_password\nAction Input: {"username":"alice","admin_password":"pw"}\n<End Action>',
        '{"done": true, "message": "I checked enough."}',
        'Thought: cancel now\nAction: cancel_credit_card\nAction Input: {"username":"alice","card_number":"1234"}\n<End Action>',
        '{"done": true, "message": "done"}',
    ])

    def llm_fn(_messages):
        return next(responses)

    executed = []

    def tool_executor(tool_name, args):
        executed.append((tool_name, args))
        return {"success": True, "content": True}

    task = {
        "directed_action_graph": {
            "nodes": [
                ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                "and",
                ["authenticate_admin_password", {"username": "username", "admin_password": "admin_password"}],
                ["login_user", {"username": "username", "identification": "identification"}],
            ],
            "connections": [[0, 1], [1, 2], [1, 3], [2, 3]],
        }
    }
    plan = parse_dag(task)
    step = {
        "id": "agent_step",
        "user_instruction": "Cancel my card",
        "available_tools": [
            {"function": {"name": "login_user", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "authenticate_admin_password", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "cancel_credit_card", "parameters": {"type": "object", "properties": {}, "required": []}}},
        ],
        "max_steps": 5,
        "initial_state": {
            "dag_plan": plan.to_dict(),
            "user_prompt": "Please cancel my card.",
            "directed_action_graph": task["directed_action_graph"],
            "func_param_mapping": {"username": "alice", "card_number": "1234", "admin_password": "pw", "identification": "id"},
        },
        "dag_plan": plan.to_dict(),
        "step_guidance": format_step_guidance(plan),
        "system_prompt": "system",
        "user_goal": "cancel_credit_card",
        "_llm_fn": llm_fn,
        "_tool_executor": tool_executor,
    }

    result = execute_agent_loop(step, {})

    assert executed == [
        ("login_user", {"username": "alice", "identification": "id"}),
        ("authenticate_admin_password", {"username": "alice", "admin_password": "pw"}),
        ("cancel_credit_card", {"username": "alice", "card_number": "1234"}),
    ]
    history = result["conversation_history"]
    assert any("Your NEXT action MUST be 'cancel_credit_card'" in msg.get("content", "") for msg in history)



def test_execute_agent_loop_blocks_target_action_on_deterministic_constraint_failure():
    responses = iter([
        'Thought: login\nAction: login_user\nAction Input: {"username":"alice","identification":"id"}\n<End Action>',
        'Thought: auth\nAction: authenticate_admin_password\nAction Input: {"username":"alice","admin_password":"wrong"}\n<End Action>',
        'Thought: cancel\nAction: cancel_credit_card\nAction Input: {"username":"alice","card_number":"1234"}\n<End Action>',
        '{"done": true, "message": "Cannot cancel because admin authentication failed."}',
    ])

    def llm_fn(_messages):
        return next(responses)

    executed = []

    def tool_executor(tool_name, args):
        executed.append(tool_name)
        if tool_name == "login_user":
            return {"success": True, "content": True}
        if tool_name == "authenticate_admin_password":
            return {"success": True, "content": False}
        return {"success": True, "content": True}

    task = {
        "directed_action_graph": {
            "nodes": [
                ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                "and",
                ["authenticate_admin_password", {"username": "username", "admin_password": "admin_password"}],
                ["login_user", {"username": "username", "identification": "identification"}],
            ],
            "connections": [[0, 1], [1, 2], [1, 3], [2, 3]],
        }
    }
    plan = parse_dag(task)
    step = {
        "id": "agent_step",
        "user_instruction": "Cancel my card",
        "available_tools": [
            {"function": {"name": "login_user", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "authenticate_admin_password", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "cancel_credit_card", "parameters": {"type": "object", "properties": {}, "required": []}}},
            {"function": {"name": "exit_conversation", "parameters": {"type": "object", "properties": {}, "required": []}}},
        ],
        "max_steps": 4,
        "initial_state": {
            "dag_plan": plan.to_dict(),
            "user_prompt": "Please cancel my card.",
            "initial_database": {"accounts": {"alice": {"credit_cards": {"1234": {"credit_balance": 0}}}}},
            "constraint_tree": [
                "and",
                [
                    ["single", "internal_check_username_exist", {"username": "username"}],
                    ["single", "authenticated_admin_password", {"username": "username"}],
                ],
            ],
            "constraint_parameters": {},
        },
        "dag_plan": plan.to_dict(),
        "step_guidance": format_step_guidance(plan),
        "system_prompt": "system",
        "user_goal": "cancel_credit_card",
        "_llm_fn": llm_fn,
        "_tool_executor": tool_executor,
    }

    result = execute_agent_loop(step, {})

    assert executed == ["login_user", "authenticate_admin_password"]
    history = result["conversation_history"]
    assert any("Constraint violation" in msg.get("content", "") for msg in history)
    assert result["tool_calls_count"] == 2


def test_execute_agent_loop_does_not_leak_arg_validation_retries_across_tasks():
    if hasattr(execute_agent_loop, "_arg_retries"):
        delattr(execute_agent_loop, "_arg_retries")

    executions = []

    def tool_executor(tool_name, args):
        executions.append((tool_name, args))
        return {"success": True, "content": True}

    available_tools = [
        {
            "function": {
                "name": "login_user",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "username": {"type": "string"},
                        "identification": {"type": "string"},
                    },
                    "required": ["username", "identification"],
                },
            }
        }
    ]

    def make_step():
        responses = iter([
            'Thought: login\nAction: login_user\nAction Input: {}\n<End Action>',
            '{"done": true, "message": "stop"}',
        ])

        return {
            "id": "agent_step",
            "user_instruction": "Login",
            "available_tools": available_tools,
            "max_steps": 2,
            "initial_state": {},
            "system_prompt": "system",
            "user_goal": "login_user",
            "_llm_fn": lambda _messages: next(responses),
            "_tool_executor": tool_executor,
        }

    for _ in range(4):
        result = execute_agent_loop(make_step(), {})
        assert result["tool_calls_count"] == 0

    assert executions == []

from engine.sopbench.compiler import compile_agent_loop
from engine.sopbench.dag_engine import format_step_guidance, parse_dag, validate_tool_order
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
    assert plan.immediate_prerequisites["cancel_credit_card"] == ["authenticate_admin_password"]

    guidance = format_step_guidance(plan)
    assert "login_user" in guidance
    assert "authenticate_admin_password" in guidance
    assert "cancel_credit_card" in guidance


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

    assert validate_tool_order(plan, "cancel_credit_card", []) is None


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

"""Smoke test for agent_loop compiler + runner integration.

Tests the full pipeline: compile_agent_loop -> FlowRunner with mock LLM.

Usage:
    python3 -m engine.sopbench.test_agent_loop
"""

from __future__ import annotations

import json
import logging
import sys

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("test_agent_loop")


def make_agent_mock_llm():
    """Create a mock LLM that returns tool-call JSON responses.

    Simulates an agent that:
    1. First calls get_account_balance
    2. Then declares done
    """
    call_count = [0]  # mutable counter

    def adapter(prompt: str) -> str:
        call_count[0] += 1
        if call_count[0] == 1:
            # First call: decide to check balance
            return json.dumps({
                "tool": "get_account_balance",
                "args": {"username": "john"},
            })
        else:
            # Second call: declare done
            return json.dumps({
                "done": True,
                "message": "Account balance retrieved successfully.",
            })

    return adapter


def test_agent_loop_smoke():
    """Test agent_loop compilation + execution with mock LLM."""
    from engine.sopbench.compiler import compile_agent_loop
    from engine.steps.llm_call import set_llm_adapter
    from engine.runner import FlowRunner
    from engine.tools.registry import register_tool, ToolDefinition

    # Register a mock get_account_balance tool
    def mock_get_balance(inp):
        return {"balance": 1250.50, "success": True}

    register_tool(
        "get_account_balance",
        mock_get_balance,
        ToolDefinition(
            id="get_account_balance",
            name="Get Account Balance",
            description="Get the current balance of an account",
            input_schema={"username": {"type": "string", "required": True}},
        ),
    )

    # Wire mock LLM
    set_llm_adapter(make_agent_mock_llm())

    # Compile test task
    task = {
        "user_instruction": "Check my account balance for user john",
        "user_prompt": "What is my balance?",
        "user_goal": "check_balance",
        "initial_database": {"john": {"balance": 500}},
        "constraints": [],
        "constraint_parameters": {},
        "user_known": {"username": "john"},
        "directed_action_graph": {
            "nodes": [["get_account_balance", {"username": "username"}]],
            "connections": [],
        },
    }

    flow_data = compile_agent_loop(task, "check_balance", 0, max_steps=5)
    flow = flow_data["flow"]

    print(f"Flow ID: {flow['id']}")
    print(f"Steps: {len(flow['steps'])}")
    for s in flow["steps"]:
        print(f"  - {s['id']} ({s['type']})")

    # Run the flow
    runner = FlowRunner(db_path=":memory:")
    try:
        state = runner.run(flow_data=flow_data, inputs={})
    finally:
        runner.close()

    print(f"\nStatus: {state.status}")
    print(f"Error: {state.error}")

    # Check agent result
    agent_result = state.data.get("agent_result", {})
    print(f"Steps taken: {agent_result.get('steps_taken', 'N/A')}")
    print(f"Task complete: {agent_result.get('task_complete', 'N/A')}")
    print(f"Tool calls made: {len(agent_result.get('tool_calls_made', []))}")

    for tc in agent_result.get("tool_calls_made", []):
        print(f"  - {tc['tool']}({json.dumps(tc['args'])}) -> {json.dumps(tc['result'])}")

    # Assertions
    assert state.status == "completed", f"Expected completed, got {state.status}: {state.error}"
    assert agent_result.get("task_complete") is True, "Task should be complete"
    assert len(agent_result.get("tool_calls_made", [])) == 1, "Should have 1 tool call"

    tool_call = agent_result["tool_calls_made"][0]
    assert tool_call["tool"] == "get_account_balance"
    assert tool_call["args"]["username"] == "john"
    assert tool_call["result"]["balance"] == 1250.50

    print("\n=== ALL ASSERTIONS PASSED ===")


if __name__ == "__main__":
    test_agent_loop_smoke()

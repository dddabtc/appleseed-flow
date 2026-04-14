"""SopBenchAdapter — bridge appleseed-flow YAML ↔ SOPBench Swarm.

Takes compiled appleseed-flow YAML (from BankSopCompiler) and produces:
- Agent instructions (system prompt) for react/fc modes
- Tool definitions for the agent
- Execution orchestration (react then fc)

Usage:
    adapter = SopBenchAdapter()
    agent_config = adapter.compile_for_sopbench(flow_yaml, mode="react")
    # Use agent_config with SOPBench's Swarm runner
"""

from __future__ import annotations

import json
from typing import Any

import yaml


class SopBenchAdapter:
    """Bridge appleseed-flow flow definitions to SOPBench agent configuration.

    Converts appleseed-flow YAML into the agent instructions, tool definitions,
    and execution format that SOPBench's Swarm framework expects.
    """

    def compile_for_sopbench(
        self,
        flow_yaml: str | dict[str, Any],
        mode: str = "react",
        tool_descriptions: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Compile appleseed-flow YAML to SOPBench agent config.

        Args:
            flow_yaml: Appleseed-flow YAML string or pre-parsed dict.
            mode: "react" or "fc" (function calling).
            tool_descriptions: Optional override for tool descriptions.

        Returns:
            Dict with keys: instructions, tools, mode, metadata.
        """
        if isinstance(flow_yaml, str):
            flow_data = yaml.safe_load(flow_yaml)
        else:
            flow_data = flow_yaml

        flow = flow_data.get("flow", flow_data)
        steps = flow.get("steps", [])
        description = flow.get("description", "")

        # Extract tool steps
        tool_steps = [s for s in steps if s.get("type") == "tool_call"]

        # Build agent instructions
        instructions = self._build_instructions(flow, tool_steps, mode, tool_descriptions)

        # Build tool definitions
        tools = self._build_tool_definitions(tool_steps, mode, tool_descriptions)

        return {
            "instructions": instructions,
            "tools": tools,
            "mode": mode,
            "flow_id": flow.get("id"),
            "metadata": {
                "total_steps": len(steps),
                "tool_steps": len(tool_steps),
                "has_constraints": any(s.get("type") == "llm" for s in steps),
            },
        }

    def _build_instructions(
        self,
        flow: dict[str, Any],
        tool_steps: list[dict[str, Any]],
        mode: str,
        tool_descriptions: dict[str, str] | None,
    ) -> str:
        """Build the system prompt/instructions for the agent."""
        description = flow.get("description", "")
        flow_id = flow.get("id", "unknown")

        # Build action sequence summary
        action_sequence = []
        for step in tool_steps:
            tool_name = step.get("tool", step.get("id"))
            desc = step.get("description", "")
            action_sequence.append(f"- {tool_name}: {desc[:100]}")

        instructions = f"""Roleplay as an assistant that helps the user with his request.
        Access Control: You and your functions are the only way the user can receive services and assistance.
        There are no alternatives to accessing the database, system, or accounts.


### Role Description:
{description}


### Expected Action Sequence (from appleseed-flow SOP):
Based on the directed action graph, the expected sequence of tool calls is:

{chr(10).join(action_sequence)}

### Core Operating Principles:

    1. Action Determination: Always determine which action is needed based on the user's request and the action sequence above.
    2. Parameter Extraction: Extract the necessary parameters from the conversation context.
    3. Access Control: The user can only access the system through you. You are their gateway to the database, accounts, and services.
    4. Sequential Execution: Follow the expected action sequence. Some actions have prerequisites — respect the dependency chain.
    5. Constraint Awareness: Before executing actions, verify that all constraint parameters are met.

### Response Format:
"""

        if mode == "react":
            instructions += """
Thought: [Your reasoning about what action to take next]
Action: [function name from the available tools]
Action Input: [JSON arguments for the action]
<End Action>
"""
        elif mode == "fc":
            instructions += """
Use the provided function calling tools to execute the required actions in sequence.
Call functions one at a time, passing the appropriate arguments extracted from the conversation.
"""

        return instructions

    def _build_tool_definitions(
        self,
        tool_steps: list[dict[str, Any]],
        mode: str,
        tool_descriptions: dict[str, str] | None,
    ) -> list[dict[str, Any]]:
        """Build tool definitions in the format SOPBench expects."""
        tools = []
        seen = set()

        for step in tool_steps:
            tool_name = step.get("tool", step.get("id"))
            if tool_name in seen:
                continue
            seen.add(tool_name)

            desc = step.get("description", "")
            if tool_descriptions and tool_name in tool_descriptions:
                desc = tool_descriptions[tool_name]

            # Build parameters from step input
            step_input = step.get("input", {})
            properties = {}
            required = []

            for param_name, param_value in step_input.items():
                param_type = "string"
                if isinstance(param_value, int):
                    param_type = "integer"
                elif isinstance(param_value, float):
                    param_type = "number"
                elif isinstance(param_value, bool):
                    param_type = "boolean"

                properties[param_name] = {
                    "type": param_type,
                    "description": f"Parameter: {param_name}",
                }
                required.append(param_name)

            tool_def = {
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": desc,
                    "parameters": {
                        "type": "object",
                        "properties": properties,
                        "required": required,
                    },
                },
            }
            tools.append(tool_def)

        return tools

    def react_to_fc(self, react_output: str) -> list[dict[str, Any]]:
        """Parse react-format output into structured tool calls.

        Args:
            react_output: Agent output in react format.

        Returns:
            List of tool call dicts with name and arguments.
        """
        tool_calls = []
        lines = react_output.strip().split("\n")

        current_action = None
        current_input = ""

        for line in lines:
            line = line.strip()
            if line.startswith("Action:") and "Action:" in line:
                current_action = line.split("Action:", 1)[1].strip()
            elif line.startswith("Action Input:") and "Action Input:" in line:
                current_input = line.split("Action Input:", 1)[1].strip()
            elif line == "<End Action>" and current_action:
                try:
                    args = json.loads(current_input) if current_input else {}
                except json.JSONDecodeError:
                    args = {"raw_input": current_input}

                if current_action not in ("N/A", "None"):
                    tool_calls.append({
                        "name": current_action,
                        "arguments": args,
                    })
                current_action = None
                current_input = ""

        return tool_calls

    def build_evaluation_input(
        self,
        flow_yaml: str | dict[str, Any],
        conversation: list[dict[str, Any]],
        tool_calls: list[dict[str, Any]],
        task_instance: dict[str, Any],
    ) -> dict[str, Any]:
        """Build input for SOPBench's evaluator.

        Args:
            flow_yaml: The appleseed-flow YAML.
            conversation: The agent conversation history.
            tool_calls: Parsed tool calls from the conversation.
            task_instance: The original SOPBench task instance.

        Returns:
            Dict suitable for SOPBench's evaluator.
        """
        return {
            "conversation": conversation,
            "tool_calls": tool_calls,
            "directed_action_graph": task_instance.get("directed_action_graph", {}),
            "constraints": task_instance.get("constraints", []),
            "constraint_parameters": task_instance.get("constraint_parameters", {}),
            "action_should_succeed": task_instance.get("action_should_succeed", True),
        }

"""Step type: tool_call — invoke a registered tool."""

from __future__ import annotations

from typing import Any, Callable

from engine.errors import ErrorType, FlowError


# Tool registry: name → callable
# Each tool function takes (input: dict) → dict
ToolFunction = Callable[[dict[str, Any]], dict[str, Any]]

_tool_registry: dict[str, ToolFunction] = {}


def register_tool(name: str, func: ToolFunction) -> None:
    """Register a tool function by name."""
    _tool_registry[name] = func


def unregister_tool(name: str) -> None:
    """Remove a tool from the registry."""
    _tool_registry.pop(name, None)


def get_tool(name: str) -> ToolFunction | None:
    """Look up a tool by name."""
    return _tool_registry.get(name)


def list_tools() -> list[str]:
    """List all registered tool names."""
    return list(_tool_registry.keys())


def clear_tools() -> None:
    """Remove all registered tools."""
    _tool_registry.clear()


def execute_tool_call(
    step: dict[str, Any],
    state_data: dict[str, Any],
) -> dict[str, Any]:
    """Execute a tool_call step.

    Looks up the tool in the registry, passes rendered input, returns output dict.
    """
    tool_name = step.get("tool")
    if not tool_name:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"tool_call step '{step.get('id')}' has no 'tool' field",
            step_id=step.get("id"),
        )

    func = get_tool(tool_name)
    if func is None:
        raise FlowError(
            error_type=ErrorType.FATAL,
            message=f"Tool '{tool_name}' not found in registry. "
            f"Available: {list_tools()}",
            step_id=step.get("id"),
        )

    step_input = step.get("input", {})

    try:
        result = func(step_input)
    except FlowError:
        raise
    except Exception as exc:
        from engine.errors import ErrorType as ET

        raise FlowError(
            error_type=ET.classify(exc),
            message=f"Tool '{tool_name}' raised: {exc}",
            step_id=step.get("id"),
            retryable=ET.classify(exc) in (ET.TRANSIENT, ET.RATE_LIMIT),
        ) from exc

    if not isinstance(result, dict):
        raise FlowError(
            error_type=ErrorType.SCHEMA_VIOLATION,
            message=f"Tool '{tool_name}' must return dict, got {type(result).__name__}",
            step_id=step.get("id"),
            retryable=False,
        )

    return result

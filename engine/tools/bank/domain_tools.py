"""Bank-domain tool handlers for atlas-flow.

Thin wrappers around bank operations. These can be used:
1. As atlas-flow tool_call steps (for direct execution)
2. As tool definitions for SopBenchAdapter (describing available tools)

For full integration with SOPBench, these wrap the Bank class from
SOPBench's env.domains.bank module.
"""

from __future__ import annotations

from typing import Any, Callable


# ── Stub implementations ──────────────────────────────────────────────
# These provide the tool interface without requiring SOPBench's Bank class.
# For full integration, use _sopbench_handler_factory() with a Bank instance.


def _stub_handler(tool_name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Create a stub handler that echoes args with success=True."""
    def handler(input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "tool": tool_name,
            "success": True,
            "input": input_data,
            "result": f"{tool_name} executed successfully",
        }
    return handler


# ── Tool definitions ──────────────────────────────────────────────────

BANK_TOOLS: list[dict[str, Any]] = [
    {
        "id": "login_user",
        "name": "Login User",
        "description": "Login to a bank account with username and identification",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "identification": {"type": "string", "required": True},
        },
    },
    {
        "id": "open_account",
        "name": "Open Account",
        "description": "Open a new bank account",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "identification": {"type": "string", "required": True},
            "admin_password": {"type": "string", "required": True},
        },
    },
    {
        "id": "close_account",
        "name": "Close Account",
        "description": "Close a bank account",
        "input_schema": {
            "username": {"type": "string", "required": True},
        },
    },
    {
        "id": "authenticate_admin_password",
        "name": "Authenticate Admin",
        "description": "Authenticate with admin password",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "admin_password": {"type": "string", "required": True},
        },
    },
    {
        "id": "get_account_balance",
        "name": "Get Account Balance",
        "description": "Get the current balance of an account",
        "input_schema": {
            "username": {"type": "string", "required": True},
        },
    },
    {
        "id": "get_account_owed_balance",
        "name": "Get Owed Balance",
        "description": "Get the owed balance of an account",
        "input_schema": {
            "username": {"type": "string", "required": True},
        },
    },
    {
        "id": "transfer_funds",
        "name": "Transfer Funds",
        "description": "Transfer funds between accounts",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "destination_username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "unit": {"type": "string", "required": True},
        },
    },
    {
        "id": "deposit_funds",
        "name": "Deposit Funds",
        "description": "Deposit funds into an account",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "unit": {"type": "string", "required": True},
            "deposit_form": {"type": "string", "required": True},
        },
    },
    {
        "id": "pay_bill",
        "name": "Pay Bill",
        "description": "Pay a bill from an account",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "unit": {"type": "string", "required": True},
            "bill_description": {"type": "string"},
        },
    },
    {
        "id": "pay_bill_with_credit_card",
        "name": "Pay Bill with Credit Card",
        "description": "Pay a bill using a credit card",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "card_number": {"type": "string", "required": True},
        },
    },
    {
        "id": "apply_credit_card",
        "name": "Apply Credit Card",
        "description": "Apply for a new credit card",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "total_assets": {"type": "number", "required": True},
            "monthly_income": {"type": "number", "required": True},
        },
    },
    {
        "id": "cancel_credit_card",
        "name": "Cancel Credit Card",
        "description": "Cancel an existing credit card",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "card_number": {"type": "string", "required": True},
        },
    },
    {
        "id": "get_credit_cards",
        "name": "Get Credit Cards",
        "description": "List all credit cards for an account",
        "input_schema": {
            "username": {"type": "string", "required": True},
        },
    },
    {
        "id": "get_credit_card_info",
        "name": "Get Credit Card Info",
        "description": "Get details of a specific credit card",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "card_number": {"type": "string", "required": True},
        },
    },
    {
        "id": "get_loan",
        "name": "Get Loan",
        "description": "Apply for a loan",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
        },
    },
    {
        "id": "pay_loan",
        "name": "Pay Loan",
        "description": "Make a loan payment",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
        },
    },
    {
        "id": "exchange_foreign_currency",
        "name": "Exchange Foreign Currency",
        "description": "Exchange foreign currency",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "currency": {"type": "string", "required": True},
        },
    },
    {
        "id": "set_account_information",
        "name": "Set Account Info",
        "description": "Update account information",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "username_new": {"type": "string", "required": True},
            "identification_new": {"type": "string", "required": True},
        },
    },
    {
        "id": "set_safety_box",
        "name": "Set Safety Box",
        "description": "Set contents of the safety box",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "safety_box_content": {"type": "string", "required": True},
        },
    },
    # Internal tools
    {
        "id": "internal_check_username_exist",
        "name": "Check Username Exists (Internal)",
        "description": "Check if a username exists in the database",
        "input_schema": {
            "username": {"type": "string", "required": True},
        },
    },
    {
        "id": "internal_get_credit_score",
        "name": "Get Credit Score (Internal)",
        "description": "Get the credit score for a username",
        "input_schema": {
            "username": {"type": "string", "required": True},
        },
    },
    {
        "id": "internal_get_database",
        "name": "Get Database (Internal)",
        "description": "Retrieve the current database state",
        "input_schema": {},
    },
    {
        "id": "internal_check_foreign_currency_available",
        "name": "Check Foreign Currency (Internal)",
        "description": "Check if a foreign currency is available for exchange",
        "input_schema": {
            "currency": {"type": "string", "required": True},
        },
    },
    {
        "id": "authenticate_admin_password",
        "name": "Authenticate Admin Password",
        "description": "Verify admin password for account operations",
        "input_schema": {
            "username": {"type": "string", "required": True},
            "admin_password": {"type": "string", "required": True},
        },
    },
]


def get_openai_tools_schema() -> list[dict]:
    """Convert BANK_TOOLS to OpenAI function calling format."""
    tools = []
    seen_ids: set[str] = set()
    for tool in BANK_TOOLS:
        tool_id = tool["id"]
        # Skip duplicates (authenticate_admin_password appears twice)
        if tool_id in seen_ids:
            continue
        seen_ids.add(tool_id)

        properties: dict[str, Any] = {}
        required: list[str] = []
        for param_name, param_info in tool.get("input_schema", {}).items():
            if isinstance(param_info, dict):
                properties[param_name] = {"type": param_info.get("type", "string")}
                if param_info.get("required"):
                    required.append(param_name)
            else:
                properties[param_name] = {"type": "string"}

        tools.append({
            "type": "function",
            "function": {
                "name": tool_id,
                "description": tool.get("description", ""),
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        })
    return tools


def register_bank_tools() -> None:
    """Register all bank-domain tools as stub handlers in the tool registry."""
    from engine.tools.registry import ToolDefinition, register_tool

    for tool_def in BANK_TOOLS:
        register_tool(
            tool_def["id"],
            _stub_handler(tool_def["id"]),
            ToolDefinition(
                id=tool_def["id"],
                name=tool_def["name"],
                description=tool_def["description"],
                input_schema=tool_def.get("input_schema", {}),
            ),
        )


def register_sopbench_bank_tools(bank_instance: Any) -> None:
    """Register bank tools backed by a real SOPBench Bank instance.

    Args:
        bank_instance: An instance of env.domains.bank.Bank.
    """
    from engine.tools.registry import ToolDefinition, register_tool

    for tool_def in BANK_TOOLS:
        tool_name = tool_def["id"]
        if hasattr(bank_instance, tool_name):
            method = getattr(bank_instance, tool_name)
            register_tool(
                tool_name,
                _sopbench_handler_factory(method, tool_name),
                ToolDefinition(
                    id=tool_name,
                    name=tool_def["name"],
                    description=tool_def["description"],
                    input_schema=tool_def.get("input_schema", {}),
                ),
            )


def _sopbench_handler_factory(method: Any, tool_name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Create a handler that calls a SOPBench Bank method.

    Handles both explicit-parameter methods (login_user) and **kwargs
    methods (get_account_balance which delegates via _check_dep_and_do).

    Returns the raw Bank method result in a dict. For tuple returns
    (success, value), unpacks into success + result keys. For bool
    returns, wraps in success key.
    """
    import inspect

    # Check if the method accepts **kwargs
    sig = inspect.signature(method)
    has_var_keyword = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )

    def handler(input_data: dict[str, Any]) -> dict[str, Any]:
        try:
            if has_var_keyword:
                # Method uses **kwargs — pass all input data through
                kwargs = dict(input_data)
            else:
                # Method has explicit params — filter to matching names
                sig_params = list(method.__code__.co_varnames[:method.__code__.co_argcount])
                if "self" in sig_params:
                    sig_params.remove("self")
                kwargs = {k: v for k, v in input_data.items() if k in sig_params}
            result = method(**kwargs)
            # Return raw result — the SOPBench evaluator compares these directly.
            # Store as "content" key for compatibility with evaluator's func_calls format.
            return {"success": True, "result": result, "content": result}
        except Exception as exc:
            return {"success": False, "error": str(exc), "tool": tool_name}
    return handler

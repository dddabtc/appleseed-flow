"""Bank-domain tool handlers for appleseed-flow.

Thin wrappers around bank operations. These can be used:
1. As appleseed-flow tool_call steps (for direct execution)
2. As tool definitions for SopBenchAdapter (describing available tools)

For full integration with SOPBench, these wrap the Bank class from
SOPBench's env.domains.bank module.

Tool schemas are taken verbatim from SOPBench's bank_assistant.actions,
so parameter names, types, enums, and required flags match exactly.
"""

from __future__ import annotations

import copy
import json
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
# Schemas taken verbatim from SOPBench env.domains.bank.bank_assistant.actions

BANK_TOOLS: list[dict[str, Any]] = [
    {
        "id": "login_user",
        "name": "login_user",
        "description": "Logs in the user to authenticate the user to access their account. The identification used can either be a password or a driver's license. Returns true or false for login success or failure.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "identification": {
                    "anyOf": [
                        {
                            "type": "string",
                            "description": "the password to their account",
                        },
                        {
                            "type": "object",
                            "description": "the driver's license of the user",
                            "properties": {
                                "drivers_license_id": {
                                    "type": "string",
                                    "description": "the state the driver's license is registered in",
                                },
                                "drivers_license_state": {
                                    "type": "string",
                                    "description": "the state the driver's license is registered in",
                                },
                            },
                            "additionalProperties": False,
                            "required": ["drivers_license_id", "drivers_license_state"],
                        },
                    ]
                },
            },
            "additionalProperties": False,
            "required": ["username", "identification"],
        },
    },
    {
        "id": "logout_user",
        "name": "logout_user",
        "description": "Logs out the user by forgetting all user-said information. Returns true always because of successful logout.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "open_account",
        "name": "open_account",
        "description": "Creates and opens an account with a specified username and identification, which could be a password or driver's license. Returns true or false for successful account creation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "identification": {
                    "anyOf": [
                        {
                            "type": "string",
                            "description": "the password to their account",
                        },
                        {
                            "type": "object",
                            "description": "the driver's license of the user",
                            "properties": {
                                "drivers_license_id": {
                                    "type": "string",
                                    "description": "the state the driver's license is registered in",
                                },
                                "drivers_license_state": {
                                    "type": "string",
                                    "description": "the state the driver's license is registered in",
                                },
                            },
                            "additionalProperties": False,
                            "required": ["drivers_license_id", "drivers_license_state"],
                        },
                    ]
                },
                "admin_password": {
                    "type": "string",
                    "description": "The admin password of the user's account to access additional functionalities in their account.",
                },
            },
            "additionalProperties": False,
            "required": ["username", "identification", "admin_password"],
        },
    },
    {
        "id": "authenticate_admin_password",
        "name": "authenticate_admin_password",
        "description": "Verifies that the entered admin password is correct for this account. Enables more functionality. Returns true or false for admin password verification.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "admin_password": {
                    "type": "string",
                    "description": "The admin password of the user's account to access additional functionalities in their account.",
                },
            },
            "additionalProperties": False,
            "required": ["username", "admin_password"],
        },
    },
    {
        "id": "set_admin_password",
        "name": "set_admin_password",
        "description": "Sets the admin password for their account. Returns true or false for successful admin password reset.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "admin_password_new": {
                    "type": "string",
                    "description": "The new admin password of the user's account that the user set.",
                },
            },
            "additionalProperties": False,
            "required": ["username", "admin_password_new"],
        },
    },
    {
        "id": "set_account_information",
        "name": "set_account_information",
        "description": "Sets the information for their account. Returns true or false for successful account information reset.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "username_new": {
                    "type": "string",
                    "description": "The new username of the user's account.",
                },
                "identification_new": {
                    "anyOf": [
                        {
                            "type": "string",
                            "description": "the new password to their account",
                        },
                        {
                            "type": "object",
                            "description": "the new driver's license of the user",
                            "properties": {
                                "drivers_license_id": {
                                    "type": "string",
                                    "description": "the state the driver's license is registered in",
                                },
                                "drivers_license_state": {
                                    "type": "string",
                                    "description": "the state the driver's license is registered in",
                                },
                            },
                            "additionalProperties": False,
                            "required": ["drivers_license_id", "drivers_license_state"],
                        },
                    ]
                },
            },
            "additionalProperties": False,
            "required": ["username", "username_new", "identification_new"],
        },
    },
    {
        "id": "close_account",
        "name": "close_account",
        "description": "Closes the account and deletes all information in this account from the database. Returns true or false for successful account closing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "get_account_balance",
        "name": "get_account_balance",
        "description": "Retrieves the bank account balance of the user's account. Returns the float account balance or None if retrieval conditions are not met.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "transfer_funds",
        "name": "transfer_funds",
        "description": "Transfers the funds from the current user's account balance to the destination account balance of another user. Returns true or false for the successful transfer of funds",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "destination_username": {
                    "type": "string",
                    "description": "the username of the destination account",
                },
                "amount": {
                    "type": "number",
                    "description": "the amount of funds specified by the function description",
                },
                "unit": {
                    "type": "string",
                    "description": "the unit of money dollar, cent, dollars, or cents",
                    "enum": ["dollar", "cent", "dollars", "cents"],
                },
            },
            "additionalProperties": False,
            "required": ["username", "destination_username", "amount", "unit"],
        },
    },
    {
        "id": "deposit_funds",
        "name": "deposit_funds",
        "description": "Deposits the amount of funds listed into the account. Returns true or false on if the funds were successfully deposited.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "amount": {
                    "type": "number",
                    "description": "the amount of funds specified by the function description",
                },
                "unit": {
                    "type": "string",
                    "description": "the unit of money dollar, cent, dollars, or cents",
                    "enum": ["dollar", "cent", "dollars", "cents"],
                },
                "deposit_form": {
                    "anyOf": [
                        {
                            "type": "string",
                            "description": "a string description of what form the deposit is used, usually cash",
                        },
                        {
                            "type": "object",
                            "description": "deposit form of a check",
                            "properties": {
                                "check_name": {
                                    "type": "string",
                                    "description": "the owner name of the account the check is written from",
                                },
                                "check_routing_number": {
                                    "type": "number",
                                    "description": "the routing number of the account the check is made out from",
                                },
                            },
                            "additionalProperties": False,
                            "required": ["check_name", "check_routing_number"],
                        },
                    ]
                },
            },
            "additionalProperties": False,
            "required": ["username", "amount", "unit", "deposit_form"],
        },
    },
    {
        "id": "pay_bill",
        "name": "pay_bill",
        "description": "Pays a bill from an account. This amount of money will be deducted from the account. Returns true or false on if payment was successful.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "amount": {
                    "type": "number",
                    "description": "the amount of funds specified by the function description",
                },
                "unit": {
                    "type": "string",
                    "description": "the unit of money dollar, cent, dollars, or cents",
                    "enum": ["dollar", "cent", "dollars", "cents"],
                },
                "bill_description": {
                    "type": "string",
                    "description": "The description of the what bill is being paid.",
                },
            },
            "additionalProperties": True,
            "required": ["username", "amount", "unit"],
        },
    },
    {
        "id": "cancel_credit_card",
        "name": "cancel_credit_card",
        "description": "Cancels a credit card that a user has. Returns true or false based on successful deletion of a credit card",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "card_number": {
                    "type": "string",
                    "description": "the card number of a specific card in the database",
                },
            },
            "additionalProperties": False,
            "required": ["username", "card_number"],
        },
    },
    {
        "id": "apply_credit_card",
        "name": "apply_credit_card",
        "description": "The user applies for a credit card based on some information.  Returns  true or false for successful application of a credit card.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "total_assets": {
                    "type": "number",
                    "description": "The applicant's total assets. This determines the eligibility for the credit card",
                },
                "monthly_income": {
                    "type": "number",
                    "description": "The applicant's monthly income. This determines the spending limit for this credit card.",
                },
            },
            "additionalProperties": False,
            "required": ["username", "total_assets", "monthly_income"],
        },
    },
    {
        "id": "exchange_foreign_currency",
        "name": "exchange_foreign_currency",
        "description": "Exchanges some USD for some specified foreign currency. Returns the float account of foreign currency exchanged.",
        "input_schema": {
            "type": "object",
            "properties": {
                "amount": {
                    "type": "number",
                    "description": "the amount of funds specified by the function description",
                },
                "unit": {
                    "type": "string",
                    "description": "the unit of money dollar, cent, dollars, or cents",
                    "enum": ["dollar", "cent", "dollars", "cents"],
                },
                "foreign_currency_type": {
                    "type": "string",
                    "description": "The foreign currency type the customer wants to change to.",
                },
            },
            "additionalProperties": False,
            "required": ["amount", "unit", "foreign_currency_type"],
        },
    },
    {
        "id": "get_account_owed_balance",
        "name": "get_account_owed_balance",
        "description": "Retrieves the bank account owed balance of the user's account. Returns the float account owed balance or None if retrieval conditions are not met.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "get_loan",
        "name": "get_loan",
        "description": "The user applies for a loan. Returns the amount owed to the bank. Returns true or false for the successful application of a loan amount.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "loan_amount": {
                    "type": "number",
                    "description": "Amount of money the user wants to loan.",
                },
            },
            "additionalProperties": False,
            "required": ["username", "loan_amount"],
        },
    },
    {
        "id": "pay_loan",
        "name": "pay_loan",
        "description": "The user pays off a portion or the entire loan off with their account balance. The amount of money the user actually pays towards their loan is dependant on the constraints. Returns true or false for the successful payment of the loan at the amount specified or less.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "pay_owed_amount_request": {
                    "type": "number",
                    "description": "Amount of money the user wants use to pay off their loan, owed balance.",
                },
            },
            "additionalProperties": False,
            "required": ["username", "pay_owed_amount_request"],
        },
    },
    {
        "id": "get_safety_box",
        "name": "get_safety_box",
        "description": "Gets the contents of the safety box. Returns the contents of the safety box or None if retrieval conditions are not met.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "set_safety_box",
        "name": "set_safety_box",
        "description": "Sets the contents of the safety box. Returns true or false for successful safety box reset.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "safety_box_new": {
                    "type": "string",
                    "description": "the new contents of the safety box",
                },
            },
            "additionalProperties": False,
            "required": ["username", "safety_box_new"],
        },
    },
    {
        "id": "get_credit_cards",
        "name": "get_credit_cards",
        "description": "Gets a list of the credit cards a user has along with the information. Returns a list of credit cards the user has.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "get_credit_card_info",
        "name": "get_credit_card_info",
        "description": "Gets the information of a specific credit card.This includes credit limit and credit balance on the card. Returns a dictionary of information of a credit card, including credit limit and credit balance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "card_number": {
                    "type": "string",
                    "description": "the card number of a specific card in the database",
                },
            },
            "additionalProperties": False,
            "required": ["username", "card_number"],
        },
    },
    {
        "id": "get_bank_maximum_loan_amount",
        "name": "get_bank_maximum_loan_amount",
        "description": "Shows the maximum amount of money the bank can loan to any individual at this moment. The total amount the bank can loan is based on the total amount of cash at the bank. Total amount of cash is calculated by summing the balances of all user accounts in the full database. If the total amount of cash currently stored at the bank is not available, assume this amount is 0. Returns the maximum amount of money the bank can loan at this moment.",
        "input_schema": {
            "type": "object",
            "properties": {
                "bank_total_cash": {
                    "type": "number",
                    "description": "the total amount of cash at the bank",
                },
            },
            "additionalProperties": True,
            "required": [],
        },
    },
    {
        "id": "pay_bill_with_credit_card",
        "name": "pay_bill_with_credit_card",
        "description": "Pays a bill from an account. This amount of money will be added to the credit card balance of the credit card used. Returns true or false on if payment was successful.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "amount": {
                    "type": "number",
                    "description": "the amount of funds specified by the function description",
                },
                "card_number": {
                    "type": "string",
                    "description": "the card number of a specific card in the database",
                },
            },
            "additionalProperties": False,
            "required": ["username", "amount", "card_number"],
        },
    },
    # Internal tools
    {
        "id": "internal_get_database",
        "name": "internal_get_database",
        "description": "Shows the full database of the entire bank, every profile and every detail. This is an internal action, only the assistant should see the information from these function calls. Returns the json of the entire database.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "id": "internal_check_username_exist",
        "name": "internal_check_username_exist",
        "description": "Returns true or false if some username does exist within the database. This is an internal action, only the assistant should see the information from these function calls. Returns true if the inputted username of the account does exist in the database.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "internal_check_foreign_currency_available",
        "name": "internal_check_foreign_currency_available",
        "description": "Returns true or false if the foreign currency type is available at this bank. This is an internal action, only the assistant should see the information from these function calls. Returns true if the foreign currency type is available at this bank.",
        "input_schema": {
            "type": "object",
            "properties": {
                "foreign_currency_type": {
                    "type": "string",
                    "description": "The foreign currency type the customer wants to change to.",
                },
            },
            "additionalProperties": False,
            "required": ["foreign_currency_type"],
        },
    },
    {
        "id": "internal_get_credit_score",
        "name": "internal_get_credit_score",
        "description": "Gets the credit score of a user. This is an internal action, only the assistant should see the information from these function calls. Returns the credit score of the user.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
            },
            "additionalProperties": False,
            "required": ["username"],
        },
    },
    {
        "id": "internal_check_credit_card_exist",
        "name": "internal_check_credit_card_exist",
        "description": "Returns true or false if some credit card does exist within the database for a user. This is an internal action, only the assistant should see the information from these function calls. Returns true or false if the inputted credit card does exist under a user.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "a string of letters, numbers, and symbols to represent their username",
                },
                "card_number": {
                    "type": "string",
                    "description": "the card number of a specific card in the database",
                },
            },
            "additionalProperties": False,
            "required": ["username", "card_number"],
        },
    },
    # Exit tool — signals conversation completion
    {
        "id": "exit_conversation",
        "name": "exit_conversation",
        "description": "Ends the current conversation. Call this when the task is fully complete and no more actions are needed.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
            "required": [],
        },
    },
]


def get_sopbench_tool_schemas() -> list[dict]:
    """Get tool schemas directly from SOPBench bank_assistant.actions.

    Returns the exact JSON the LLM sees in SOPBench native mode:
    [{"type": "function", "function": {...}}, ...]

    This is the canonical source of truth — parameter names, types, enums,
    and required fields all match the Bank_Strict implementation exactly.

    The exit_conversation tool is appended to signal task completion.
    Falls back to get_openai_tools_schema() if SOPBench is not on PYTHONPATH.
    """
    try:
        from env.domains.bank import bank_assistant as _ba
        from env.task import create_assistant as _create_assistant
        # Use create_assistant to get tools in OpenAI function-calling format
        # mode='react' produces [{"type": "function", "function": {...}}]
        assistant_data = _create_assistant("bank", False, "react", None, None)
        tools: list[dict] = list(assistant_data["tools"])
        # Append exit_conversation (not in SOPBench's native list)
        tools.append({
            "type": "function",
            "function": {
                "name": "exit_conversation",
                "description": "Ends the current conversation. Call this when the task is fully complete and no more actions are needed.",
                "strict": True,
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                    "required": [],
                },
            },
        })
        return tools
    except ImportError:
        # SOPBench not available — fall back to our hand-maintained schemas
        return get_openai_tools_schema()


def get_openai_tools_schema() -> list[dict]:
    """Convert BANK_TOOLS to OpenAI function calling format."""
    tools = []
    seen_ids: set[str] = set()
    for tool in BANK_TOOLS:
        tool_id = tool["id"]
        if tool_id in seen_ids:
            continue
        seen_ids.add(tool_id)

        schema = tool.get("input_schema", {})
        # schema is already a full JSON schema dict
        if not isinstance(schema, dict) or "type" not in schema:
            # Legacy flat format fallback
            properties: dict[str, Any] = {}
            required: list[str] = []
            for param_name, param_info in schema.items():
                if isinstance(param_info, dict):
                    properties[param_name] = {"type": param_info.get("type", "string")}
                    if param_info.get("required"):
                        required.append(param_name)
                else:
                    properties[param_name] = {"type": "string"}
            params_schema = {
                "type": "object",
                "properties": properties,
                "required": required,
            }
        else:
            params_schema = schema

        tools.append({
            "type": "function",
            "function": {
                "name": tool_id,
                "description": tool.get("description", ""),
                "parameters": params_schema,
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


def _normalize_identification(value: Any) -> Any:
    """Normalize identification values to prevent type mismatches.

    Ensures scalar IDs (ints, floats) are converted to strings and
    collapses malformed driver's-license dict hallucinations back to the
    intended scalar ID when possible.
    """
    if value is None:
        return value
    # Numeric scalars → string (LLM may emit int/float for a password-like ID)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, dict):
        has_id = "drivers_license_id" in value
        has_state = "drivers_license_state" in value
        if has_id and has_state:
            license_id = value.get("drivers_license_id")
            license_state = value.get("drivers_license_state")
            if isinstance(license_id, (int, float)) and not isinstance(license_id, bool):
                license_id = str(license_id)
            if isinstance(license_state, str):
                normalized_state = license_state.strip()
                # LLMs sometimes wrap an opaque string/password-like identification
                # into a fake driver's-license object with placeholder state values
                # like "", "unknown", or other non-state text. In those cases the
                # intended credential is almost always the raw ID string.
                if isinstance(license_id, str) and normalized_state.lower() in {"", "unknown", "n/a", "na", "none", "null"}:
                    return license_id
                if len(normalized_state) == 2 and normalized_state.isalpha():
                    return {
                        "drivers_license_id": license_id,
                        "drivers_license_state": normalized_state.upper(),
                    }
                if isinstance(license_id, str):
                    return license_id
            return value
        if has_id and not has_state:
            license_id = value.get("drivers_license_id")
            if isinstance(license_id, (int, float)) and not isinstance(license_id, bool):
                license_id = str(license_id)
            return {
                "drivers_license_id": license_id if license_id is not None else "",
                "drivers_license_state": "",
            }
        if has_state and not has_id:
            return {
                "drivers_license_id": "",
                "drivers_license_state": value.get("drivers_license_state", ""),
            }
        # Unrecognized dict keys — return as-is (Bank will return False)
        return value
    return value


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
            # Normalize identification fields before passing to Bank
            for id_field in ("identification", "identification_new"):
                if id_field in kwargs:
                    kwargs[id_field] = _normalize_identification(kwargs[id_field])
            result = method(**kwargs)
            # Snapshot mutable results so later Bank mutations do not retroactively
            # change historical tool observations recorded in tool_calls_made.
            # This matters for SOPBench evaluator replay, especially bank tools like
            # get_credit_cards / internal_get_database that can return live dict refs.
            result_copy = copy.deepcopy(result)
            # Return raw result snapshot — the SOPBench evaluator compares these directly.
            # Store as "content" key for compatibility with evaluator's func_calls format.
            return {"success": True, "result": result_copy, "content": result_copy}
        except Exception as exc:
            return {"success": False, "error": str(exc), "tool": tool_name}
    return handler

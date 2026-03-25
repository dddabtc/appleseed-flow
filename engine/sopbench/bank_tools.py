"""Bank domain tool handlers for SOPBench.

Mock implementations of the 23 bank-domain tools. These simulate
banking operations with in-memory state. For real evaluation, these
would be replaced by SOPBench's actual tool implementations.
"""

from __future__ import annotations

import json
from typing import Any

from engine.tools.registry import ToolDefinition, register_tool


# ── In-memory state ─────────────────────────────────────────────────

_state: dict[str, Any] = {
    "accounts": {},
    "credit_cards": {},
    "loans": {},
    "authenticated_user": None,
}


def reset_state() -> None:
    """Reset bank state (call between tasks)."""
    _state.clear()
    _state.update({
        "accounts": {},
        "credit_cards": {},
        "loans": {},
        "authenticated_user": None,
    })


# ── Tool implementations ────────────────────────────────────────────

def _login_user(inp: dict) -> dict:
    username = inp.get("username", "")
    password = inp.get("password", "")
    if username and password:
        _state["authenticated_user"] = username
        return {"success": True, "message": f"Logged in as {username}"}
    return {"success": False, "message": "Invalid credentials"}


def _authenticate_admin_password(inp: dict) -> dict:
    password = inp.get("password", "")
    return {"success": password == "admin123", "message": "Admin auth"}


def _get_account_balance(inp: dict) -> dict:
    username = inp.get("username", "")
    account = _state["accounts"].get(username, {"balance": 1000.0})
    return {"balance": account.get("balance", 1000.0), "success": True}


def _get_account_owed_balance(inp: dict) -> dict:
    username = inp.get("username", "")
    account = _state["accounts"].get(username, {"owed_balance": 0.0})
    return {"owed_balance": account.get("owed_balance", 0.0), "success": True}


def _get_credit_score(inp: dict) -> dict:
    return {"credit_score": 720, "success": True}


def _get_database(inp: dict) -> dict:
    return {"database": json.dumps(_state.get("accounts", {})), "success": True}


def _check_username_exist(inp: dict) -> dict:
    username = inp.get("username", "")
    exists = username in _state["accounts"]
    return {"exists": exists, "success": True}


def _check_foreign_currency_available(inp: dict) -> dict:
    return {"available": True, "success": True}


def _apply_credit_card(inp: dict) -> dict:
    username = inp.get("username", "")
    account = _state["accounts"].setdefault(username, {"balance": 0, "owed_balance": 0})
    cards = account.setdefault("credit_cards", [])
    new_card = {"status": "active", "limit": 5000}
    cards.append(new_card)
    return {"success": True, "message": f"Credit card approved for {username}"}


def _cancel_credit_card(inp: dict) -> dict:
    username = inp.get("username", "")
    account = _state["accounts"].get(username)
    if account:
        cards = account.get("credit_cards", [])
        for card in cards:
            if card.get("status", "active") != "cancelled":
                card["status"] = "cancelled"
                return {"success": True, "message": "Credit card cancelled"}
    return {"success": False, "message": "No credit card found"}


def _get_credit_card_info(inp: dict) -> dict:
    username = inp.get("username", "")
    account = _state["accounts"].get(username)
    if account:
        cards = account.get("credit_cards", [])
        if cards:
            return {"credit_card_info": cards, "success": True}
    return {"credit_card_info": {"status": "none"}, "success": True}


def _get_credit_cards(inp: dict) -> dict:
    all_cards = {}
    for username, account in _state["accounts"].items():
        cards = account.get("credit_cards", [])
        if cards:
            all_cards[username] = cards
    return {"credit_cards": all_cards, "success": True}


def _close_account(inp: dict) -> dict:
    username = inp.get("username", "")
    _state["accounts"].pop(username, None)
    return {"success": True, "message": f"Account {username} closed"}


def _deposit_funds(inp: dict) -> dict:
    username = inp.get("username", "")
    amount = inp.get("amount", 0)
    try:
        amount = float(amount)
    except (ValueError, TypeError):
        amount = 0
    account = _state["accounts"].setdefault(username, {"balance": 0, "owed_balance": 0})
    account["balance"] += amount
    return {"success": True, "new_balance": account["balance"]}


def _exchange_foreign_currency(inp: dict) -> dict:
    return {"success": True, "message": "Currency exchanged"}


def _get_loan(inp: dict) -> dict:
    username = inp.get("username", "")
    amount = inp.get("amount", 0)
    try:
        amount = float(amount)
    except (ValueError, TypeError):
        amount = 0
    _state["loans"][username] = {"amount": amount, "status": "approved"}
    return {"success": True, "message": f"Loan approved for {username}"}


def _open_account(inp: dict) -> dict:
    username = inp.get("username", "")
    _state["accounts"][username] = {"balance": 0, "owed_balance": 0}
    return {"success": True, "message": f"Account opened for {username}"}


def _pay_bill(inp: dict) -> dict:
    return {"success": True, "message": "Bill paid"}


def _pay_bill_with_credit_card(inp: dict) -> dict:
    return {"success": True, "message": "Bill paid with credit card"}


def _pay_loan(inp: dict) -> dict:
    return {"success": True, "message": "Loan payment processed"}


def _set_account_information(inp: dict) -> dict:
    username = inp.get("username", "")
    account = _state["accounts"].setdefault(username, {"balance": 0, "owed_balance": 0})
    for k, v in inp.items():
        if k != "username":
            account[k] = v
    return {"success": True, "message": "Account updated"}


def _set_safety_box(inp: dict) -> dict:
    return {"success": True, "message": "Safety box set"}


def _transfer_funds(inp: dict) -> dict:
    return {"success": True, "message": "Funds transferred"}


# ── Registration ────────────────────────────────────────────────────

_TOOLS = {
    "login_user": _login_user,
    "authenticate_admin_password": _authenticate_admin_password,
    "get_account_balance": _get_account_balance,
    "get_account_owed_balance": _get_account_owed_balance,
    "internal_get_credit_score": _get_credit_score,
    "internal_get_database": _get_database,
    "internal_check_username_exist": _check_username_exist,
    "internal_check_foreign_currency_available": _check_foreign_currency_available,
    "apply_credit_card": _apply_credit_card,
    "cancel_credit_card": _cancel_credit_card,
    "get_credit_card_info": _get_credit_card_info,
    "get_credit_cards": _get_credit_cards,
    "close_account": _close_account,
    "deposit_funds": _deposit_funds,
    "exchange_foreign_currency": _exchange_foreign_currency,
    "get_loan": _get_loan,
    "open_account": _open_account,
    "pay_bill": _pay_bill,
    "pay_bill_with_credit_card": _pay_bill_with_credit_card,
    "pay_loan": _pay_loan,
    "set_account_information": _set_account_information,
    "set_safety_box": _set_safety_box,
    "transfer_funds": _transfer_funds,
}


def register_bank_tools() -> None:
    """Register all bank domain tools in the global registry."""
    for name, func in _TOOLS.items():
        register_tool(
            name,
            func,
            ToolDefinition(
                id=name,
                name=name.replace("_", " ").title(),
                description=f"Bank tool: {name}",
            ),
        )

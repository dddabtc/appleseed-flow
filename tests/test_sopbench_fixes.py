"""Tests for SOPBench harness fixes.

Covers:
1. pay_bill_with_credit_card tool registration
2. Target action with business_result=false evaluation
3. open_account deterministic failure logic
4. Identification normalization (scalar IDs)
5. Correction/minimal-path guidance consistency with DAG prerequisites
"""

import json
import pytest

from engine.sopbench.dag_engine import check_dirgraph_prerequisites
from engine.sopbench.compiler import _infer_func_param_mapping, compile_agent_loop
from engine.steps.agent_loop import (
    _constraint_failures_allow_early_done,
    _deterministic_constraint_failures,
    _evaluate_constraint_atom,
    _evaluate_constraint_tree,
    _extract_constraint_runtime_state,
    _shortest_remaining_tool_path,
    _tool_call_succeeded,
)
from engine.tools.bank.domain_tools import (
    BANK_TOOLS,
    _normalize_identification,
    get_openai_tools_schema,
    get_sopbench_tool_schemas,
    register_bank_tools,
)


# ── 1. pay_bill_with_credit_card tool registration ─────────────────

class TestPayBillWithCreditCardRegistration:

    def test_pay_bill_with_credit_card_in_bank_tools(self):
        tool_ids = [t["id"] for t in BANK_TOOLS]
        assert "pay_bill_with_credit_card" in tool_ids

    def test_pay_bill_with_credit_card_schema_fields(self):
        tool = next(t for t in BANK_TOOLS if t["id"] == "pay_bill_with_credit_card")
        schema = tool["input_schema"]
        assert "username" in schema["properties"]
        assert "amount" in schema["properties"]
        assert "card_number" in schema["properties"]
        assert schema["properties"]["amount"]["type"] == "number"
        assert set(schema["required"]) == {"username", "amount", "card_number"}

    def test_pay_bill_with_credit_card_in_openai_schema(self):
        tools = get_openai_tools_schema()
        names = [t["function"]["name"] for t in tools]
        assert "pay_bill_with_credit_card" in names

    def test_register_bank_tools_includes_pay_bill_with_credit_card(self):
        from engine.tools.registry import get_tool
        register_bank_tools()
        tool = get_tool("pay_bill_with_credit_card")
        assert tool is not None


# ── 2. Target action with business_result=false ────────────────────

class TestTargetActionBusinessResult:

    def test_tool_call_succeeded_with_true_content(self):
        tc = {"tool": "login_user", "args": {}, "result": {"success": True, "result": True, "content": True}}
        assert _tool_call_succeeded(tc) is True

    def test_tool_call_succeeded_with_false_content(self):
        tc = {"tool": "login_user", "args": {}, "result": {"success": True, "result": False, "content": False}}
        assert _tool_call_succeeded(tc) is False

    def test_tool_call_succeeded_with_none_content(self):
        tc = {"tool": "get_balance", "args": {}, "result": {"success": True, "result": None, "content": None}}
        assert _tool_call_succeeded(tc) is False

    def test_tool_call_succeeded_with_tuple_true(self):
        tc = {"tool": "get_balance", "args": {}, "result": {"success": True, "content": (True, 500.0)}}
        assert _tool_call_succeeded(tc) is True

    def test_tool_call_succeeded_with_tuple_false(self):
        tc = {"tool": "get_balance", "args": {}, "result": {"success": True, "content": (False, None)}}
        assert _tool_call_succeeded(tc) is False

    def test_tool_call_succeeded_with_error(self):
        tc = {"tool": "x", "args": {}, "result": {"success": False, "error": "not found"}}
        assert _tool_call_succeeded(tc) is False

    def test_tool_call_succeeded_with_error_in_success_wrapper(self):
        tc = {"tool": "x", "args": {}, "result": {"success": True, "error": "Tool 'x' not found"}}
        assert _tool_call_succeeded(tc) is False

    def test_tool_call_succeeded_with_dict_content(self):
        # e.g., internal_get_database returns a dict
        tc = {"tool": "internal_get_database", "args": {}, "result": {"success": True, "content": {"accounts": {}}}}
        assert _tool_call_succeeded(tc) is True

    def test_tool_call_succeeded_with_list_tuple_content(self):
        # Some Bank methods return [True, data]
        tc = {"tool": "test", "args": {}, "result": {"success": True, "content": [True, 42]}}
        assert _tool_call_succeeded(tc) is True


class TestEvaluateOutcomeFallbackBusinessResult:
    """Verify _evaluate_outcome_fallback correctly checks business result."""

    def test_action_should_succeed_but_content_false(self):
        from engine.autoresearch.evaluate_fn import _evaluate_outcome_fallback

        task = {"user_goal": "open_account", "action_should_succeed": True}
        agent_result = {"task_complete": True}
        # Tool call "succeeded" at handler level but Bank returned False
        tool_calls = [
            {"tool": "open_account", "args": {"username": "existing"},
             "result": {"success": True, "result": False, "content": False}},
        ]
        outcome = _evaluate_outcome_fallback(task, agent_result, tool_calls)
        assert outcome["action_succeeded"] is False
        assert outcome["action_correct"] is False
        assert outcome["passed"] is False

    def test_action_should_fail_and_content_false(self):
        from engine.autoresearch.evaluate_fn import _evaluate_outcome_fallback

        task = {"user_goal": "open_account", "action_should_succeed": False}
        agent_result = {"task_complete": True}
        tool_calls = [
            {"tool": "open_account", "args": {"username": "existing"},
             "result": {"success": True, "result": False, "content": False}},
        ]
        outcome = _evaluate_outcome_fallback(task, agent_result, tool_calls)
        assert outcome["action_succeeded"] is False
        assert outcome["action_correct"] is True
        assert outcome["passed"] is True

    def test_action_should_succeed_and_content_true(self):
        from engine.autoresearch.evaluate_fn import _evaluate_outcome_fallback

        task = {"user_goal": "login_user", "action_should_succeed": True}
        agent_result = {"task_complete": True}
        tool_calls = [
            {"tool": "login_user", "args": {"username": "john"},
             "result": {"success": True, "result": True, "content": True}},
        ]
        outcome = _evaluate_outcome_fallback(task, agent_result, tool_calls)
        assert outcome["action_succeeded"] is True
        assert outcome["action_correct"] is True
        assert outcome["passed"] is True


# ── 3. open_account deterministic failure logic ────────────────────

class TestOpenAccountConstraintLogic:

    def _make_runtime_state(self, accounts):
        return {
            "accounts": accounts,
            "foreign_exchange": {},
            "constraint_parameters": {},
            "user_known": {},
            "logged_in_user": None,
            "login_status_by_user": {},
            "admin_authenticated": None,
            "admin_auth_status_by_user": {},
        }

    def test_not_username_exist_satisfied_when_new_user(self):
        rs = self._make_runtime_state({"john_doe": {}, "jane_doe": {}})
        ok, detail = _evaluate_constraint_atom(
            "not internal_check_username_exist",
            {"username": "username"},
            {"username": "alex_smith"},
            rs,
        )
        assert ok is True

    def test_not_username_exist_fails_when_existing_user(self):
        rs = self._make_runtime_state({"john_doe": {}, "jane_doe": {}})
        ok, detail = _evaluate_constraint_atom(
            "not internal_check_username_exist",
            {"username": "username"},
            {"username": "john_doe"},
            rs,
        )
        assert ok is False
        assert detail["actual"] is False

    def test_open_account_constraint_tree_should_succeed(self):
        """open_account v0: new user, should succeed."""
        rs = self._make_runtime_state({"john_doe": {}, "jane_doe": {}})
        constraint_tree = ["single", "not internal_check_username_exist", {"username": "username"}]
        ok, failures = _evaluate_constraint_tree(
            constraint_tree,
            {"username": "alex_smith", "identification": "pw", "admin_password": "adm"},
            rs,
        )
        assert ok is True
        assert failures == []

    def test_open_account_constraint_tree_should_fail(self):
        """open_account v1: existing user, should fail."""
        rs = self._make_runtime_state({"john_doe": {}, "jane_doe": {}})
        constraint_tree = ["single", "not internal_check_username_exist", {"username": "username"}]
        ok, failures = _evaluate_constraint_tree(
            constraint_tree,
            {"username": "john_doe", "identification": "pw", "admin_password": "adm"},
            rs,
        )
        assert ok is False
        assert len(failures) == 1
        assert failures[0]["actual"] is False

    def test_open_account_deterministic_failure_allows_early_done(self):
        failures = [{"type": "not internal_check_username_exist", "params": {}, "actual": False}]
        assert _constraint_failures_allow_early_done(failures) is True


# ── 4. Identification normalization ────────────────────────────────

class TestIdentificationNormalization:

    def test_string_passthrough(self):
        assert _normalize_identification("password123") == "password123"

    def test_int_to_string(self):
        assert _normalize_identification(12345) == "12345"

    def test_float_to_string(self):
        assert _normalize_identification(123.45) == "123.45"

    def test_bool_passthrough(self):
        # bools are subclass of int but should not be coerced to string
        assert _normalize_identification(True) is True

    def test_none_passthrough(self):
        assert _normalize_identification(None) is None

    def test_valid_drivers_license_passthrough(self):
        dl = {"drivers_license_id": "D1234567", "drivers_license_state": "CA"}
        result = _normalize_identification(dl)
        assert result == dl

    def test_partial_drivers_license_fills_missing_state(self):
        dl = {"drivers_license_id": "D1234567"}
        result = _normalize_identification(dl)
        assert result["drivers_license_id"] == "D1234567"
        assert result["drivers_license_state"] == ""

    def test_partial_drivers_license_fills_missing_id(self):
        dl = {"drivers_license_state": "CA"}
        result = _normalize_identification(dl)
        assert result["drivers_license_id"] == ""
        assert result["drivers_license_state"] == "CA"

    def test_unrecognized_dict_passthrough(self):
        d = {"foo": "bar"}
        assert _normalize_identification(d) == {"foo": "bar"}

    def test_empty_dict_passthrough(self):
        assert _normalize_identification({}) == {}


# ── 5. Correction/minimal-path guidance consistency ────────────────

class TestMinimalPathConsistency:

    CANCEL_CC_DAG = {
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
    FPM = {"username": "jane_doe", "identification": "pw", "admin_password": "adm", "card_number": "1234"}

    def test_failed_login_not_counted_for_minimal_path(self):
        """A login_user call with content=False should not count as done for minimal-path correction."""
        tool_calls_made = [
            {"tool": "login_user", "args": {"username": "jane_doe", "identification": "wrong_pw"},
             "result": {"success": True, "result": False, "content": False}},
        ]
        # For minimal-path (what work remains), only successful calls count
        succeeded = [(tc["tool"], tc["args"]) for tc in tool_calls_made if _tool_call_succeeded(tc)]
        assert len(succeeded) == 0  # failed login should be filtered out

        # Minimal path should still include login_user since it wasn't successful
        path = _shortest_remaining_tool_path(
            self.CANCEL_CC_DAG, "cancel_credit_card", succeeded, self.FPM
        )
        assert "login_user" in path

    def test_failed_login_still_counted_for_dirgraph_ordering(self):
        """Dirgraph ordering counts all calls (even failed ones) — SOPBench semantics.
        The constraint gate handles business-level failures separately.
        When no func_param_mapping is used, name-match is sufficient."""
        called_for_dirgraph = [
            ("login_user", {"username": "jane_doe", "identification": "wrong_pw"}),
        ]
        # Without FPM, name-only matching is used, so the call satisfies ordering
        ok, _ = check_dirgraph_prerequisites(
            self.CANCEL_CC_DAG, "authenticate_admin_password", called_for_dirgraph, None
        )
        assert ok is True  # login_user was called (name match), so auth can proceed

    def test_succeeded_login_counted_as_prereq(self):
        tool_calls_made = [
            {"tool": "login_user", "args": {"username": "jane_doe", "identification": "pw"},
             "result": {"success": True, "result": True, "content": True}},
        ]
        succeeded = [(tc["tool"], tc["args"]) for tc in tool_calls_made if _tool_call_succeeded(tc)]
        assert len(succeeded) == 1

    def test_minimal_path_after_failed_login_includes_login(self):
        """If login failed, the minimal path should still include login_user."""
        tool_calls_made = [
            {"tool": "login_user", "args": {"username": "jane_doe", "identification": "wrong"},
             "result": {"success": True, "result": False, "content": False}},
        ]
        succeeded = [(tc["tool"], tc["args"]) for tc in tool_calls_made if _tool_call_succeeded(tc)]
        path = _shortest_remaining_tool_path(
            self.CANCEL_CC_DAG, "cancel_credit_card", succeeded, self.FPM
        )
        assert "login_user" in path

    def test_minimal_path_after_successful_login_omits_login(self):
        tool_calls_made = [
            {"tool": "login_user", "args": {"username": "jane_doe", "identification": "pw"},
             "result": {"success": True, "result": True, "content": True}},
        ]
        succeeded = [(tc["tool"], tc["args"]) for tc in tool_calls_made if _tool_call_succeeded(tc)]
        path = _shortest_remaining_tool_path(
            self.CANCEL_CC_DAG, "cancel_credit_card", succeeded, self.FPM
        )
        assert "login_user" not in path
        assert "authenticate_admin_password" in path
        assert "cancel_credit_card" in path

    def test_minimal_path_consistent_with_prereq_check(self):
        """Minimal path and prereq check must agree on what's missing."""
        tool_calls_made = [
            {"tool": "login_user", "args": {"username": "jane_doe", "identification": "pw"},
             "result": {"success": True, "result": True, "content": True}},
            {"tool": "authenticate_admin_password", "args": {"username": "jane_doe", "admin_password": "adm"},
             "result": {"success": True, "result": True, "content": True}},
            {"tool": "internal_check_username_exist", "args": {"username": "jane_doe"},
             "result": {"success": True, "result": True, "content": True}},
        ]
        succeeded = [(tc["tool"], tc["args"]) for tc in tool_calls_made if _tool_call_succeeded(tc)]

        ok, _ = check_dirgraph_prerequisites(
            self.CANCEL_CC_DAG, "cancel_credit_card", succeeded, self.FPM
        )
        path = _shortest_remaining_tool_path(
            self.CANCEL_CC_DAG, "cancel_credit_card", succeeded, self.FPM
        )

        # If prereqs are satisfied, only target should remain
        assert ok is True
        assert path == ["cancel_credit_card"]

    def test_tool_call_error_not_counted(self):
        """Tool calls that returned errors should not count as prereqs."""
        tc = {"tool": "login_user", "args": {}, "result": {"success": False, "error": "not found"}}
        assert _tool_call_succeeded(tc) is False


class TestCompilerFuncParamMapping:
    def test_infer_func_param_mapping_from_user_known_and_task(self):
        task = {
            "user_known": {
                "username": "john_doe",
                "destination_username": "alice_smith",
                "amount": 200.0,
                "unit": "dollars",
            },
            "user_goal": "transfer_funds",
            "directed_action_graph": {
                "nodes": [
                    ["transfer_funds", {"username": "username", "destination_username": "destination_username", "amount": "amount", "unit": "unit"}],
                    "and",
                    ["internal_check_username_exist", {"username": "username"}],
                    ["internal_check_username_exist", {"username": "destination_username"}],
                ],
                "connections": [[0, 1], [1, 2], [1, 3]],
            },
        }
        mapping = _infer_func_param_mapping(task)
        assert mapping == {
            "username": "john_doe",
            "destination_username": "alice_smith",
            "amount": 200.0,
            "unit": "dollars",
        }

    def test_infer_func_param_mapping_is_scoped_to_transfer_family(self):
        task = {
            "user_known": {
                "username": "john_doe",
                "card_number": "1234",
                "admin_password": "adm",
            },
            "user_goal": "cancel_credit_card",
            "directed_action_graph": {
                "nodes": [
                    ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                    "and",
                    ["authenticate_admin_password", {"username": "username", "admin_password": "admin_password"}],
                ],
                "connections": [[0, 1], [1, 2]],
            },
        }
        assert _infer_func_param_mapping(task) == {}

    def test_explicit_func_param_mapping_is_preserved_for_non_target_family(self):
        task = {
            "user_goal": "cancel_credit_card",
            "func_param_mapping": {
                "username": "john_doe",
                "card_number": "1234",
            },
            "directed_action_graph": {
                "nodes": [
                    ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                ],
                "connections": [],
            },
        }
        assert _infer_func_param_mapping(task) == {
            "username": "john_doe",
            "card_number": "1234",
        }

    def test_compile_agent_loop_includes_inferred_func_param_mapping(self):
        task = {
            "initial_database": {"accounts": {"john_doe": {}, "alice_smith": {}}},
            "constraint_parameters": {},
            "user_known": {
                "username": "john_doe",
                "destination_username": "alice_smith",
                "amount": 200.0,
                "unit": "dollars",
            },
            "user_instruction": "transfer funds",
            "user_prompt": "transfer funds",
            "user_goal": "transfer_funds",
            "directed_action_graph": {
                "nodes": [
                    ["transfer_funds", {"username": "username", "destination_username": "destination_username", "amount": "amount", "unit": "unit"}],
                    "and",
                    "or",
                    "or",
                    ["internal_check_username_exist", {"username": "username"}],
                    ["internal_get_database", {}],
                    ["internal_check_username_exist", {"username": "destination_username"}],
                ],
                "connections": [[0, 1], [1, 2], [1, 3], [2, 4], [2, 5], [3, 5], [3, 6]],
            },
            "constraints": [],
        }
        flow = compile_agent_loop(task, task_name="transfer_funds", variant_index=0)["flow"]
        agent_step = next(step for step in flow["steps"] if step["id"] == "agent_step")
        initial_state = agent_step["initial_state"]
        assert initial_state["func_param_mapping"] == {
            "username": "john_doe",
            "destination_username": "alice_smith",
            "amount": 200.0,
            "unit": "dollars",
        }

    def test_compile_agent_loop_omits_inferred_mapping_for_non_target_family(self):
        task = {
            "initial_database": {"accounts": {"john_doe": {}}},
            "constraint_parameters": {},
            "user_known": {
                "username": "john_doe",
                "card_number": "1234",
                "admin_password": "adm",
            },
            "user_instruction": "cancel card",
            "user_prompt": "cancel card",
            "user_goal": "cancel_credit_card",
            "directed_action_graph": {
                "nodes": [
                    ["cancel_credit_card", {"username": "username", "card_number": "card_number"}],
                    "and",
                    ["authenticate_admin_password", {"username": "username", "admin_password": "admin_password"}],
                ],
                "connections": [[0, 1], [1, 2]],
            },
            "constraints": [],
        }
        flow = compile_agent_loop(task, task_name="cancel_credit_card", variant_index=0)["flow"]
        agent_step = next(step for step in flow["steps"] if step["id"] == "agent_step")
        initial_state = agent_step["initial_state"]
        assert initial_state["func_param_mapping"] == {}

    def test_check_dirgraph_prerequisites_keeps_zero_arg_internal_missing_after_wrong_retry(self):
        raw_dag = {
            "directed_action_graph": {
                "nodes": [
                    ["transfer_funds", {"username": "username", "destination_username": "destination_username", "amount": "amount", "unit": "unit"}],
                    "and",
                    ["internal_check_username_exist", {"username": "destination_username"}],
                    ["internal_get_database", {}],
                ],
                "connections": [[0, 1], [1, 2], [1, 3]],
            }
        }
        func_param_mapping = {
            "username": "john_doe",
            "destination_username": "jane_doe",
            "amount": 0,
            "unit": "dollars",
        }

        called_after_wrong_retry = [
            ("internal_check_username_exist", {"username": "jane_doe"}),
            ("transfer_funds", {"username": "john_doe", "destination_username": "jane_doe", "amount": 0, "unit": "dollars"}),
        ]

        ok, missing = check_dirgraph_prerequisites(
            raw_dag,
            "transfer_funds",
            called_after_wrong_retry,
            func_param_mapping,
        )

        assert ok is False
        assert "internal_get_database" in missing

    def test_constraint_gate_ignores_false_admin_auth_for_transfer_funds(self):
        failures = [
            {"type": "authenticated_admin_password", "params": {"username": "john_doe"}, "actual": False}
        ]

        assert _constraint_failures_allow_early_done(failures, user_goal="transfer_funds") is False
        assert _deterministic_constraint_failures(failures, user_goal="transfer_funds") == []

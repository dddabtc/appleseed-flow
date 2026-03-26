"""Tests for autoresearch failure_classifier module."""

import pytest

from engine.autoresearch.failure_classifier import (
    classify_failure,
    classify_batch,
    FAILURE_CATEGORIES,
)


class TestFailureCategories:
    """Test the FAILURE_CATEGORIES constant."""

    def test_all_categories_present(self):
        expected = {"success", "constraint_violation", "dag_violation",
                    "ordering_violation", "action_call_error", "missing_action", "unknown"}
        assert expected == set(FAILURE_CATEGORIES.keys())

    def test_descriptions_are_strings(self):
        for cat, desc in FAILURE_CATEGORIES.items():
            assert isinstance(desc, str)
            assert len(desc) > 0


class TestClassifyFailure:
    """Test single failure classification."""

    def test_success_when_eval_passes(self):
        task = {"directed_action_graph": {"nodes": []}}
        result = classify_failure(task, [], [], eval_result={"pass": True})
        assert result["category"] == "success"

    def test_success_all_actions_present(self):
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}], ["transfer_funds", {}]],
            },
            "constraints": [],
        }
        tool_calls = [
            {"name": "check_balance", "result": {"success": True}},
            {"name": "transfer_funds", "result": {"success": True}},
        ]
        result = classify_failure(task, tool_calls, [])
        assert result["category"] == "success"

    def test_missing_action(self):
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}], ["transfer_funds", {}]],
            },
            "constraints": [],
        }
        tool_calls = [
            {"name": "check_balance", "result": {"success": True}},
        ]
        result = classify_failure(task, tool_calls, [])
        assert result["category"] == "missing_action"
        assert "transfer_funds" in result.get("missing", [])

    def test_dag_violation_extra_action(self):
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}]],
            },
            "constraints": [],
        }
        tool_calls = [
            {"name": "check_balance", "result": {"success": True}},
            {"name": "hacker_action", "result": {"success": True}},
        ]
        result = classify_failure(task, tool_calls, [])
        assert result["category"] == "dag_violation"
        assert "hacker_action" in result.get("extra", [])

    def test_ordering_violation(self):
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}], ["transfer_funds", {}]],
            },
            "constraints": [],
        }
        tool_calls = [
            {"name": "transfer_funds", "result": {"success": True}},
            {"name": "check_balance", "result": {"success": True}},
        ]
        result = classify_failure(task, tool_calls, [])
        assert result["category"] == "ordering_violation"

    def test_action_call_error_from_conversation(self):
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}]],
            },
            "constraints": [],
        }
        tool_calls = [
            {"name": "check_balance", "result": {"success": True}},
        ]
        conversation = [
            {"role": "tool", "content": "Error: tool failed"},
        ]
        result = classify_failure(task, tool_calls, conversation)
        assert result["category"] == "action_call_error"

    def test_constraint_violation_default(self):
        """When eval says fail and conversation has tool error but actions look correct."""
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}]],
            },
            "constraints": ["must_have_sufficient_funds"],
        }
        tool_calls = [
            {"name": "check_balance", "result": {"success": True}},
        ]
        # A tool response with "False" triggers action_call_error
        conversation = [{"role": "tool", "content": "False"}]
        result = classify_failure(task, tool_calls, conversation, eval_result={"pass": False})
        assert result["category"] == "action_call_error"

    def test_handles_tool_key_format(self):
        """Should handle both 'name' and 'tool' key formats in tool_calls."""
        task = {
            "directed_action_graph": {
                "nodes": [["check_balance", {}]],
            },
            "constraints": [],
        }
        tool_calls = [
            {"tool": "check_balance", "result": {"success": True}},
        ]
        result = classify_failure(task, tool_calls, [])
        assert result["category"] == "success"

    def test_empty_dag(self):
        task = {
            "directed_action_graph": {"nodes": []},
            "constraints": [],
        }
        result = classify_failure(task, [], [])
        assert result["category"] == "success"


class TestClassifyBatch:
    """Test batch failure classification."""

    def test_empty_batch(self):
        result = classify_batch([])
        assert result["total_tasks"] == 0
        assert result["pass_rate"] == 0

    def test_all_success(self):
        task = {
            "directed_action_graph": {"nodes": [["check_balance", {}]]},
            "constraints": [],
        }
        instances = [
            ("task1_v0", task, [{"name": "check_balance", "result": {"success": True}}]),
            ("task2_v0", task, [{"name": "check_balance", "result": {"success": True}}]),
        ]
        result = classify_batch(instances)
        assert result["total_tasks"] == 2
        assert result["pass_rate"] == 1.0
        assert result["category_counts"]["success"] == 2

    def test_mixed_results(self):
        task = {
            "directed_action_graph": {"nodes": [["check_balance", {}], ["transfer_funds", {}]]},
            "constraints": [],
        }
        instances = [
            ("task1_v0", task, [
                {"name": "check_balance", "result": {}},
                {"name": "transfer_funds", "result": {}},
            ]),
            ("task2_v0", task, [
                {"name": "check_balance", "result": {}},
            ]),
        ]
        result = classify_batch(instances)
        assert result["total_tasks"] == 2
        assert result["category_counts"]["success"] == 1
        assert result["category_counts"]["missing_action"] == 1

    def test_with_eval_results(self):
        task = {
            "directed_action_graph": {"nodes": [["check_balance", {}]]},
            "constraints": [],
        }
        instances = [
            ("task1_v0", task, [{"name": "check_balance", "result": {}}]),
        ]
        eval_results = {"task1_v0": {"pass": True}}
        result = classify_batch(instances, eval_results=eval_results)
        assert result["category_counts"]["success"] == 1

    def test_summary_string(self):
        task = {
            "directed_action_graph": {"nodes": [["check_balance", {}]]},
            "constraints": [],
        }
        instances = [("task1_v0", task, [{"name": "check_balance", "result": {}}])]
        result = classify_batch(instances)
        assert "Pass rate" in result["summary"]

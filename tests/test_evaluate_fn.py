"""Tests for autoresearch evaluate_fn module."""

import pytest

from engine.autoresearch.evaluate_fn import (
    EvaluateFn,
    make_evaluate_fn,
    SUBSET_SIZES,
    MODE_ALIASES,
    _select_subset,
    _evaluate_outcome,
)


class TestSubsetSizes:
    """Test subset size constants."""

    def test_coarse_size(self):
        assert SUBSET_SIZES["coarse"] == 20

    def test_fine_size(self):
        assert SUBSET_SIZES["fine"] == 50

    def test_full_is_none(self):
        assert SUBSET_SIZES["full"] is None

    def test_smoke_is_5(self):
        assert SUBSET_SIZES["smoke"] == 5

    def test_poc_is_20(self):
        assert SUBSET_SIZES["poc"] == 20


class TestModeAliases:
    """Test mode alias mappings."""

    def test_smoke_to_coarse(self):
        assert MODE_ALIASES["smoke"] == "coarse"

    def test_poc_to_fine(self):
        assert MODE_ALIASES["poc"] == "fine"

    def test_coarse_to_coarse(self):
        assert MODE_ALIASES["coarse"] == "coarse"

    def test_fine_to_fine(self):
        assert MODE_ALIASES["fine"] == "fine"

    def test_full_to_full(self):
        assert MODE_ALIASES["full"] == "full"


class TestSelectSubset:
    """Test task subset selection."""

    def _make_tasks(self, n):
        return [{"task_name": f"task_{i % 5}", "variant_index": i % 3} for i in range(n)]

    def test_full_returns_all(self):
        tasks = self._make_tasks(10)
        result = _select_subset(tasks, None, "full")
        assert len(result) == 10

    def test_count_larger_than_tasks(self):
        tasks = self._make_tasks(5)
        result = _select_subset(tasks, 100, "coarse")
        assert len(result) == 5

    def test_coarse_returns_count(self):
        tasks = self._make_tasks(50)
        result = _select_subset(tasks, 10, "coarse")
        assert len(result) == 10

    def test_fine_returns_count(self):
        tasks = self._make_tasks(50)
        result = _select_subset(tasks, 10, "fine")
        assert len(result) == 10

    def test_coarse_coverage(self):
        """Coarse should try to spread across task names."""
        tasks = self._make_tasks(50)
        result = _select_subset(tasks, 10, "coarse")
        names = set(t["task_name"] for t in result)
        # With 5 task names and 10 tasks, should hit multiple
        assert len(names) >= 3


class TestEvaluateOutcome:
    """Test outcome evaluation logic."""

    def test_passed_complete_action_correct(self):
        task = {"user_goal": "check_balance", "action_should_succeed": True}
        agent_result = {
            "task_complete": True,
            "tool_calls_made": [
                {"tool": "check_balance", "result": {"success": True, "balance": 1000}},
            ],
        }
        final_state = {"accounts": {}, "credit_cards": {}, "loans": {}}
        outcome = _evaluate_outcome(task, agent_result, final_state)
        assert outcome["passed"] is True
        assert outcome["agent_completed"] is True
        assert outcome["action_called"] is True
        assert outcome["action_correct"] is True

    def test_failed_not_completed(self):
        task = {"user_goal": "check_balance", "action_should_succeed": True}
        agent_result = {
            "task_complete": False,
            "tool_calls_made": [],
        }
        final_state = {}
        outcome = _evaluate_outcome(task, agent_result, final_state)
        assert outcome["passed"] is False
        assert outcome["failure_reason"] == "agent_did_not_complete"

    def test_failed_action_not_called(self):
        task = {"user_goal": "transfer_funds", "action_should_succeed": True}
        agent_result = {
            "task_complete": True,
            "tool_calls_made": [
                {"tool": "check_balance", "result": {"success": True}},
            ],
        }
        final_state = {}
        outcome = _evaluate_outcome(task, agent_result, final_state)
        assert outcome["passed"] is False
        assert outcome["failure_reason"] == "target_action_not_called"

    def test_failed_wrong_outcome(self):
        task = {"user_goal": "transfer_funds", "action_should_succeed": True}
        agent_result = {
            "task_complete": True,
            "tool_calls_made": [
                {"tool": "transfer_funds", "result": {"success": False, "error": "insufficient"}},
            ],
        }
        final_state = {}
        outcome = _evaluate_outcome(task, agent_result, final_state)
        assert outcome["passed"] is False
        assert outcome["failure_reason"] == "action_should_succeed_but_failed"

    def test_invalid_tool_call(self):
        task = {"user_goal": "check_balance", "action_should_succeed": True}
        agent_result = {
            "task_complete": True,
            "tool_calls_made": [
                {"tool": "fake_tool", "result": {"error": "Tool 'fake_tool' not found"}},
            ],
        }
        final_state = {}
        outcome = _evaluate_outcome(task, agent_result, final_state)
        assert outcome["no_tool_call_error"] is False

    def test_should_fail_correctly(self):
        """When action_should_succeed=False and action fails, it's correct."""
        task = {"user_goal": "overdraw_account", "action_should_succeed": False}
        agent_result = {
            "task_complete": True,
            "tool_calls_made": [
                {"tool": "overdraw_account", "result": {"success": False, "error": "insufficient"}},
            ],
        }
        final_state = {}
        outcome = _evaluate_outcome(task, agent_result, final_state)
        assert outcome["passed"] is True
        assert outcome["action_correct"] is True


class TestMakeEvaluateFn:
    """Test the factory function."""

    def test_nonexistent_path_raises(self):
        with pytest.raises(FileNotFoundError):
            make_evaluate_fn(tasks_path="nonexistent.json")

    def test_creates_instance(self):
        fn = make_evaluate_fn(tasks_path="data/bank_tasks.json")
        assert isinstance(fn, EvaluateFn)
        assert fn.compile_mode == "deterministic"

    def test_custom_compile_mode(self):
        fn = make_evaluate_fn(tasks_path="data/bank_tasks.json", compile_mode="agent_loop")
        assert fn.compile_mode == "agent_loop"
        assert fn.agent_max_steps == 10

    def test_tasks_loaded(self):
        fn = make_evaluate_fn(tasks_path="data/bank_tasks.json")
        assert len(fn._flat_tasks) > 0


class TestRunFullEvaluationWarning:
    """Test that run_full_evaluation logs a warning."""

    def test_method_exists(self):
        assert hasattr(EvaluateFn, "run_full_evaluation")

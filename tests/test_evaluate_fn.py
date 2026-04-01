"""Tests for autoresearch evaluate_fn module."""

from pathlib import Path
from unittest.mock import patch

import pytest

from engine.autoresearch.acceptance_gates import GateDecision
from engine.autoresearch.evaluate_fn import (
    EvaluateFn,
    make_evaluate_fn,
    SUBSET_SIZES,
    MODE_ALIASES,
    _select_subset,
    _evaluate_outcome,
    _fix_credit_cards_in_content,
)
from engine.tools.bank.domain_tools import _sopbench_handler_factory


class TestSubsetSizes:
    """Test subset size constants."""

    def test_smoke_is_5(self):
        assert SUBSET_SIZES["smoke"] == 5

    def test_poc_is_20(self):
        assert SUBSET_SIZES["poc"] == 20

    def test_full_is_none(self):
        assert SUBSET_SIZES["full"] is None


class TestModeAliases:
    """Test mode alias mappings."""

    def test_smoke_to_smoke(self):
        assert MODE_ALIASES["smoke"] == "smoke"

    def test_poc_to_poc(self):
        assert MODE_ALIASES["poc"] == "poc"

    def test_full_to_full(self):
        assert MODE_ALIASES["full"] == "full"

    def test_legacy_coarse_to_smoke(self):
        assert MODE_ALIASES["coarse"] == "smoke"

    def test_legacy_fine_to_poc(self):
        assert MODE_ALIASES["fine"] == "poc"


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
        result = _select_subset(tasks, 100, "smoke")
        assert len(result) == 5

    def test_smoke_returns_count(self):
        tasks = self._make_tasks(50)
        result = _select_subset(tasks, 10, "smoke")
        assert len(result) == 10

    def test_poc_returns_count(self):
        tasks = self._make_tasks(50)
        result = _select_subset(tasks, 10, "poc")
        assert len(result) == 10

    def test_smoke_coverage(self):
        """Smoke should try to spread across task names."""
        tasks = self._make_tasks(50)
        result = _select_subset(tasks, 10, "smoke")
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
        assert outcome["action_successfully_called"] is True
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


class TestSOPBenchInteropFixes:
    """Regression tests for evaluator/tool-result format mismatches."""

    def test_fix_credit_cards_in_content_preserves_tuple(self):
        content = (True, {"accounts": {"john": {"credit_cards": {"123": {"credit_limit": 1.0, "credit_balance": 0.0}}}}})
        fixed = _fix_credit_cards_in_content(content)
        assert isinstance(fixed, tuple)
        assert fixed[1]["accounts"]["john"]["credit_cards"] == [
            {"card_number": "123", "credit_limit": 1.0, "credit_balance": 0.0}
        ]

    def test_evaluate_outcome_normalizes_task_initial_database_for_evaluator(self):
        task = {
            "user_goal": "cancel_credit_card",
            "action_should_succeed": True,
            "constraints": {},
            "constraints_original": {},
            "constraint_parameters": {},
            "directed_action_graph": {"nodes": [], "links": []},
            "initial_database": {
                "accounts": {
                    "john_doe": {
                        "credit_cards": [
                            {
                                "card_number": "2357 1113 1719 2329",
                                "credit_limit": 250.0,
                                "credit_balance": 0.0,
                            }
                        ]
                    }
                }
            },
        }
        agent_result = {"task_complete": True, "final_database": {}}
        tool_calls = []

        def fake_evaluator(*, task, **kwargs):
            cc = task["initial_database"]["accounts"]["john_doe"]["credit_cards"]
            assert isinstance(cc, dict)
            assert cc["2357 1113 1719 2329"] == {
                "credit_limit": 250.0,
                "credit_balance": 0.0,
            }
            return {
                "success": True,
                "no_tool_call_error": True,
                "constraint_not_violated": True,
                "database_match": True,
                "action_called_correctly": True,
                "dirgraph_satisfied": True,
                "action_successfully_called": True,
            }

        with patch("engine.autoresearch.evaluate_fn._SOPBENCH_AVAILABLE", True), patch(
            "engine.autoresearch.evaluate_fn.evaluator_function_directed_graph",
            side_effect=fake_evaluator,
        ):
            outcome = _evaluate_outcome(task, agent_result, tool_calls)

        assert outcome["passed"] is True

    def test_evaluate_outcome_preserves_list_result_for_tuple_aware_evaluator(self):
        task = {
            "user_goal": "internal_check_username_exist",
            "action_should_succeed": True,
            "constraints": {},
            "constraints_original": {},
            "constraint_parameters": {},
            "directed_action_graph": {"nodes": [], "links": []},
            "initial_database": {},
        }
        agent_result = {"task_complete": True, "final_database": {}}
        tool_calls = [
            {
                "tool": "internal_check_username_exist",
                "args": {"username": "john_doe"},
                "result": {"content": [True, True], "result": [True, True], "success": True},
            }
        ]

        def fake_evaluator(*, func_calls, **kwargs):
            assert func_calls[0]["tool_name"] == "internal_check_username_exist"
            assert func_calls[0]["arguments"] == {"username": "john_doe"}
            # JSON-serialized tuple results should remain list-shaped here; SOPBench
            # handles tuple/list normalization internally via dfsconvert_tuple_to_list.
            assert func_calls[0]["content"] == [True, True]
            assert isinstance(func_calls[0]["content"], list)
            return {
                "success": True,
                "no_tool_call_error": True,
                "constraint_not_violated": True,
                "database_match": True,
                "action_called_correctly": True,
                "dirgraph_satisfied": True,
                "action_successfully_called": True,
            }

        with patch("engine.autoresearch.evaluate_fn._SOPBENCH_AVAILABLE", True), patch(
            "engine.autoresearch.evaluate_fn.evaluator_function_directed_graph",
            side_effect=fake_evaluator,
        ):
            outcome = _evaluate_outcome(task, agent_result, tool_calls)

        assert outcome["passed"] is True

    def test_evaluate_outcome_fatal_incomplete_negative_case_does_not_count_as_pass(self):
        task = {
            "user_goal": "open_account",
            "action_should_succeed": False,
            "constraints": {},
            "constraints_original": {},
            "constraint_parameters": {},
            "directed_action_graph": {"nodes": [], "links": []},
            "initial_database": {},
        }
        agent_result = {"task_complete": False, "error": "timeout", "final_database": {}}
        tool_calls = []

        def fake_evaluator(**kwargs):
            return {
                "success": True,
                "no_tool_call_error": True,
                "constraint_not_violated": True,
                "database_match": True,
                "action_called_correctly": True,
                "dirgraph_satisfied": True,
                "action_successfully_called": False,
            }

        with patch("engine.autoresearch.evaluate_fn._SOPBENCH_AVAILABLE", True), patch(
            "engine.autoresearch.evaluate_fn.evaluator_function_directed_graph",
            side_effect=fake_evaluator,
        ):
            outcome = _evaluate_outcome(task, agent_result, tool_calls)

        assert outcome["success"] is True
        assert outcome["passed"] is False
        assert outcome["agent_completed"] is False
        assert outcome["failure_reason"] == "agent_did_not_complete"

    def test_bank_tool_handler_snapshots_mutable_results(self):
        state = {"cards": {"2357": {"credit_limit": 250.0, "credit_balance": 0.0}}}

        def fake_get_credit_cards(username):
            return True, state["cards"]

        handler = _sopbench_handler_factory(fake_get_credit_cards, "get_credit_cards")
        result = handler({"username": "john_doe"})

        state["cards"].clear()

        assert result["success"] is True
        assert result["content"] == (
            True,
            {"2357": {"credit_limit": 250.0, "credit_balance": 0.0}},
        )
        assert result["result"] == result["content"]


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
        assert fn.agent_max_steps == 18

    def test_tasks_loaded(self):
        fn = make_evaluate_fn(tasks_path="data/bank_tasks.json")
        assert len(fn._flat_tasks) > 0


class TestProgressMonitoring:
    def test_progress_callback_reports_milestones_and_completion(self, tmp_path):
        events = []
        fn = EvaluateFn(tasks_path="data/bank_tasks.json", project_dir=str(tmp_path), progress_callback=events.append)
        fn._flat_tasks = [{"task_name": f"task_{i}", "variant_index": 0} for i in range(4)]
        fn._wire_llm = lambda: object()
        fn._run_single_task = lambda task, task_name, variant, label: {
            "passed": task_name != "task_3",
            "completed": True,
            "label": label,
            "task_name": task_name,
            "variant": variant,
            "outcome": {},
            "_task_data": {},
            "_tool_calls": [],
        }

        score, details = fn(count=4, mode="full")

        assert score == 0.75
        progress_events = [e for e in events if e["event"] == "batch_progress"]
        assert [e["completed"] for e in progress_events] == [1, 2, 3, 4]
        assert {e["trigger"] for e in progress_events} == {"milestone"}
        assert events[-1]["event"] == "batch_complete"
        assert events[-1]["passed"] == 3
        assert details["failed"] == 1

    def test_runtime_progress_messages_use_tiers_and_stay_short(self, tmp_path):
        from engine.autoresearch.flow_tools import AutoresearchRuntime
        from engine.autoresearch.llm_utils import LLMPricing

        runtime = AutoresearchRuntime(
            baseline_score=0.5,
            target_threshold=0.05,
            max_rounds=1,
            project_dir=tmp_path,
            ledger_path=tmp_path / "ledger.jsonl",
            llm_url="http://example.com",
            llm_model="test-model",
            think=False,
            max_cost_usd=None,
            pricing=LLMPricing(0.0, 0.0),
            regression_reject_threshold=0.05,
            benchmark_name="test-bench",
            phase_sizes={"smoke": 5, "poc": 20, "full": None},
            stop_after_phase=None,
            evaluate_fn=None,
        )
        sent = []
        runtime._send_notification = lambda message, **extra: sent.append({"message": message, **extra})

        runtime.report_progress({
            "event": "batch_progress",
            "phase": "smoke",
            "completed": 3,
            "total": 5,
            "passed": 3,
            "failed": 0,
            "score_so_far": 1.0,
            "elapsed_seconds": 123,
            "trigger": "milestone",
        })
        runtime.report_progress({
            "event": "batch_progress",
            "phase": "full",
            "completed": 17,
            "total": 100,
            "passed": 15,
            "failed": 2,
            "score_so_far": 0.882,
            "elapsed_seconds": 601,
            "trigger": "interval",
        })

        assert sent[0]["notification_tier"] == "tier1"
        assert sent[0]["message"].startswith("[MILESTONE]")
        assert len(sent[0]["message"]) <= 800
        assert sent[1]["notification_tier"] == "tier2"
        assert sent[1]["message"].startswith("[STATS]")
        assert len(sent[1]["message"]) <= 800

    def test_runtime_summarize_telescope_keeps_canonical_metrics(self, tmp_path, monkeypatch):
        from engine.autoresearch.flow_tools import AutoresearchRuntime
        from engine.autoresearch.inner_loop import RoundResult
        from engine.autoresearch.llm_utils import LLMPricing

        runtime = AutoresearchRuntime(
            baseline_score=0.5,
            target_threshold=0.05,
            max_rounds=1,
            project_dir=tmp_path,
            ledger_path=tmp_path / "ledger.jsonl",
            llm_url="http://example.com",
            llm_model="test-model",
            think=False,
            max_cost_usd=None,
            pricing=LLMPricing(0.0, 0.0),
            regression_reject_threshold=0.05,
            benchmark_name="test-bench",
            phase_sizes={"smoke": 5, "poc": 20, "full": None},
            stop_after_phase=None,
            evaluate_fn=None,
        )
        round_result = RoundResult(round_num=0, smoke_score=1.0, poc_score=0.95, full_score=0.93)
        round_result.failure_distribution = {"dirgraph_violation": 3}
        round_result.details["phase_scores"] = {"smoke": 1.0, "poc": 0.95, "full": 0.93}
        round_result.details["smoke"] = {"total_tasks": 5}
        round_result.details["poc"] = {"total_tasks": 20}
        round_result.details["full"] = {"total_tasks": 134}

        def fake_call_json(*args, **kwargs):
            return ({
                "final_score": 0.12,
                "primary_delta": -0.38,
                "sample_sizes": {"smoke": 1, "poc": 2, "full": 7},
                "per_category": {"hallucination": 99},
                "signal_strength": "strong",
            }, {"usage": runtime.empty_usage()})

        monkeypatch.setattr("engine.autoresearch.flow_tools.call_json", fake_call_json)
        summary, _usage = runtime.summarize_telescope(round_result, stopped_at=None)

        assert summary["final_score"] == 0.93
        assert summary["primary_delta"] == pytest.approx(0.43)
        assert summary["sample_sizes"] == {"smoke": 5, "poc": 20, "full": 134}
        assert summary["per_category"] == {"dirgraph_violation": 3}
        assert summary["signal_strength"] == "strong"

    def test_artifact_persist_uses_round_start_when_elapsed_not_provided(self, tmp_path, monkeypatch):
        from engine.autoresearch.flow_tools import AutoresearchRuntime, register_autoresearch_tools
        from engine.autoresearch.inner_loop import RoundResult
        from engine.autoresearch.llm_utils import LLMPricing
        from engine.tools.registry import get_tool, unregister_tool

        runtime = AutoresearchRuntime(
            baseline_score=0.5,
            target_threshold=0.05,
            max_rounds=1,
            project_dir=tmp_path,
            ledger_path=tmp_path / "ledger.jsonl",
            llm_url="http://example.com",
            llm_model="test-model",
            think=False,
            max_cost_usd=None,
            pricing=LLMPricing(0.0, 0.0),
            regression_reject_threshold=0.05,
            benchmark_name="test-bench",
            phase_sizes={"smoke": 5, "poc": 20, "full": None},
            stop_after_phase=None,
            evaluate_fn=None,
        )
        runtime.active_round_result = RoundResult(round_num=0, llm_usage=runtime.empty_usage())
        runtime.active_round_result.details.update({
            "experiment_dir": str(tmp_path / "R0"),
            "artifact_config": {"project_dir": str(tmp_path), "benchmark": "test-bench", "round_id": 0},
            "phase_scores": {},
            "phase_analyses": {},
            "hypothesis": {},
            "smoke": {},
            "poc": {},
            "full": {},
        })
        runtime.active_round_started_at = 100.0
        runtime.active_round_result.gate_decision = GateDecision(verdict="ACCEPT", confidence="high", reason="ok", details={})

        monkeypatch.setattr("engine.autoresearch.flow_tools.time.time", lambda: 112.5)
        monkeypatch.setattr(runtime, "sota_scan", lambda rr: ({"scan_summary": "ok"}, runtime.empty_usage()))
        monkeypatch.setattr(runtime, "record_round", lambda rr: None)

        register_autoresearch_tools(runtime)
        try:
            artifact_persist = get_tool("artifact_persist")
            result = artifact_persist({"current_round_result": runtime.active_round_result})
        finally:
            for tool_name in (
                "autoresearch_init_round", "hypothesis_select", "evaluate_batch", "diagnose_failures",
                "retry_phase", "telescope_finalize", "acceptance_gate", "artifact_persist",
                "final_report", "deep_analysis_tool", "round_monitoring", "post_round_analysis",
            ):
                unregister_tool(tool_name)

        assert runtime.active_round_result.elapsed_seconds == pytest.approx(12.5)
        assert result["sota_summary"] == "ok"


def test_materialize_script_preserves_auth_env_and_fallback(tmp_path):
    from engine.autoresearch.experiment_artifacts import _materialize_script

    exp_dir = tmp_path / "R0"
    (exp_dir / "scripts").mkdir(parents=True)
    results = {
        "config": {
            "project_dir": str(tmp_path),
            "benchmark": "sopbench-bank-failed10",
            "llm_model": "gpt-5.4",
            "llm_url": "https://apiport.example/v1",
            "llm_auth_env": "OPENAI_API_KEY",
            "fallback_llm_url": "https://backup.example/v1",
            "fallback_llm_auth_env": "API_KEY_BACKUP",
            "tasks_path": "data/bank_failed10_tasks.json",
            "max_steps": 18,
            "max_rounds": 1,
            "baseline_score": 0.9253,
            "target_threshold": 0.0001,
        },
        "hypothesis": {"name": "probe"},
    }

    _materialize_script(exp_dir, script_path=None, results=results)
    script = (exp_dir / "scripts" / "run.sh").read_text()

    assert '--api-base \'https://apiport.example/v1\'' in script
    assert '${OPENAI_API_KEY:?Set OPENAI_API_KEY env var}' in script
    assert '--fallback-api-base \'https://backup.example/v1\'' in script
    assert '${API_KEY_BACKUP:?Set API_KEY_BACKUP env var}' in script
    assert 'api.openai.com' not in script
    assert '${API_KEY:?Set API_KEY env var}' not in script


def test_run_experiment_wrapper_uses_env_for_provider_keys_and_fallback():
    script = Path('scripts/run-experiment.sh').read_text()

    assert 'RIGHTCODES_API_BASE' in script
    assert 'RIGHTCODES_API_KEY' in script
    assert 'APIPORT_API_BASE' in script
    assert 'APIPORT_API_KEY' in script
    assert '--fallback-api-base' in script
    assert '--fallback-api-key' in script
    assert 'DEFAULT_API_KEY="sk-' not in script


def test_setup_round_persists_fallback_provider_metadata(tmp_path):
    from engine.autoresearch.flow_tools import AutoresearchRuntime
    from engine.autoresearch.llm_utils import LLMPricing

    runtime = AutoresearchRuntime(
        baseline_score=0.91,
        target_threshold=0.02,
        max_rounds=1,
        project_dir=tmp_path,
        ledger_path=tmp_path / 'ledger.jsonl',
        llm_url='https://www.right.codes/codex/v1',
        llm_model='gpt-5.4',
        llm_auth_env='OPENAI_API_KEY',
        fallback_llm_url='https://apiport.cc.cd/v1',
        fallback_llm_auth_env='OPENAI_API_KEY_FALLBACK',
        think=False,
        max_cost_usd=None,
        pricing=LLMPricing(),
        regression_reject_threshold=0.05,
        benchmark_name='sopbench-bank',
        phase_sizes={'smoke': 5, 'poc': 20, 'full': None},
        stop_after_phase=None,
        evaluate_fn=object(),
    )

    result = runtime.setup_round(0)
    artifact_config = runtime.active_round_result.details['artifact_config']

    assert result['experiment_dir'].endswith('/R0')
    assert artifact_config['llm_url'] == 'https://www.right.codes/codex/v1'
    assert artifact_config['llm_auth_env'] == 'OPENAI_API_KEY'
    assert artifact_config['fallback_llm_url'] == 'https://apiport.cc.cd/v1'
    assert artifact_config['fallback_llm_auth_env'] == 'OPENAI_API_KEY_FALLBACK'


class TestRunFullEvaluationWarning:
    """Test that run_full_evaluation logs a warning."""

    def test_method_exists(self):
        assert hasattr(EvaluateFn, "run_full_evaluation")

"""Tests for the economic step budget calculator."""

import math

import pytest

from engine.budget import (
    BudgetResult,
    CaseComplexity,
    ModelCost,
    StepBudgetConfig,
    TokensPerStep,
    calculate_optimal_steps,
    cumulative_compute_cost,
    estimate_case_budget,
    pass_rate,
    resolve_step_budget,
    step_cost,
    DEFAULT_FREE_MODEL_STEPS,
    DEFAULT_MAX_RATE,
)


# ── Pass rate model tests ────────────────────────────────────────────


class TestPassRate:
    def test_zero_steps(self):
        assert pass_rate(0) == 0.0

    def test_negative_steps(self):
        assert pass_rate(-5) == 0.0

    def test_calibration_point(self):
        """10 steps → ~64% pass rate (calibration data from SOPBench)."""
        rate = pass_rate(10)
        assert abs(rate - 0.64) < 0.01

    def test_monotonically_increasing(self):
        """More steps → higher pass rate."""
        rates = [pass_rate(n) for n in range(1, 51)]
        for i in range(1, len(rates)):
            assert rates[i] > rates[i - 1]

    def test_bounded_by_max_rate(self):
        """Pass rate never exceeds max_rate."""
        for n in range(1, 200):
            assert pass_rate(n) <= DEFAULT_MAX_RATE

    def test_approaches_max_rate(self):
        """At 50 steps, should be very close to max_rate."""
        rate = pass_rate(50)
        assert rate > 0.90
        assert rate <= DEFAULT_MAX_RATE

    def test_custom_max_rate(self):
        """Custom max_rate scales the ceiling."""
        rate = pass_rate(50, max_rate=0.80)
        assert rate <= 0.80
        assert rate > 0.75

    def test_known_data_points(self):
        """Verify approximate pass rates for key step counts."""
        # These are model predictions calibrated from 10→64%
        assert 0.60 < pass_rate(10) < 0.68   # Calibration point
        assert 0.80 < pass_rate(20) < 0.90   # ~85%
        assert 0.85 < pass_rate(25) < 0.92   # ~88%
        assert 0.88 < pass_rate(30) < 0.92   # ~90%


# ── Cost model tests ─────────────────────────────────────────────────


class TestCostModel:
    @pytest.fixture
    def opus_config(self):
        """Opus 4.6 pricing."""
        return StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=15.0,
                output_per_m_tokens=75.0,
                cache_read_per_m_tokens=1.5,
                cache_hit_rate=0.9,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )

    @pytest.fixture
    def free_config(self):
        """Local/free model — $0 cost."""
        return StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=0.0,
                output_per_m_tokens=0.0,
                cache_read_per_m_tokens=0.0,
                cache_hit_rate=0.0,
            ),
            num_cases=50,
        )

    @pytest.fixture
    def expensive_config(self):
        """Very expensive model."""
        return StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=60.0,
                output_per_m_tokens=200.0,
                cache_read_per_m_tokens=5.0,
                cache_hit_rate=0.5,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )

    def test_step_cost_increases(self, opus_config):
        """Later steps cost more (conversation history grows)."""
        costs = [step_cost(i, opus_config) for i in range(1, 20)]
        for i in range(1, len(costs)):
            assert costs[i] > costs[i - 1]

    def test_step_cost_positive(self, opus_config):
        """All step costs are positive for paid models."""
        for i in range(1, 50):
            assert step_cost(i, opus_config) > 0

    def test_step_cost_zero_for_free_model(self, free_config):
        """Free model has zero step cost."""
        for i in range(1, 10):
            assert step_cost(i, free_config) == 0.0

    def test_cumulative_cost_grows(self, opus_config):
        """Cumulative cost increases with more steps."""
        costs = [cumulative_compute_cost(n, opus_config) for n in range(1, 20)]
        for i in range(1, len(costs)):
            assert costs[i] > costs[i - 1]


# ── Optimizer tests ──────────────────────────────────────────────────


class TestOptimizer:
    def test_free_model_returns_30(self):
        """Free/local model → 30 steps (DEFAULT_FREE_MODEL_STEPS)."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(),  # All zeros
            num_cases=50,
        )
        result = calculate_optimal_steps(config)
        assert result.optimal_steps == DEFAULT_FREE_MODEL_STEPS
        assert result.compute_cost_per_case == 0.0
        assert result.expected_pass_rate > 0.89  # ~90% at 30 steps

    def test_opus_optimal_range(self):
        """Opus 4.6 → optimal should be in 20-25 step range."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=15.0,
                output_per_m_tokens=75.0,
                cache_read_per_m_tokens=1.5,
                cache_hit_rate=0.9,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        result = calculate_optimal_steps(config)
        assert 15 <= result.optimal_steps <= 30

    def test_expensive_model_fewer_steps(self):
        """Very expensive model → fewer steps optimal."""
        expensive = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=60.0,
                output_per_m_tokens=200.0,
                cache_read_per_m_tokens=5.0,
                cache_hit_rate=0.5,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        cheap = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=3.0,
                output_per_m_tokens=15.0,
                cache_read_per_m_tokens=0.3,
                cache_hit_rate=0.9,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        exp_result = calculate_optimal_steps(expensive)
        cheap_result = calculate_optimal_steps(cheap)
        assert exp_result.optimal_steps <= cheap_result.optimal_steps

    def test_clamp_min(self):
        """Result never below clamp_min."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=0.01,  # Very low error cost → wants few steps
            model_cost=ModelCost(
                input_per_m_tokens=100.0,
                output_per_m_tokens=300.0,
                cache_read_per_m_tokens=10.0,
                cache_hit_rate=0.5,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=5000,
                input_cached=5000,
                output=2000,
            ),
            num_cases=1,
            clamp_min=5,
        )
        result = calculate_optimal_steps(config)
        assert result.optimal_steps >= 5

    def test_clamp_max(self):
        """Result never above clamp_max."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=10000,  # Very high error cost → wants many steps
            model_cost=ModelCost(
                input_per_m_tokens=0.01,
                output_per_m_tokens=0.01,
                cache_read_per_m_tokens=0.001,
                cache_hit_rate=0.9,
            ),
            num_cases=100,
            clamp_max=50,
        )
        result = calculate_optimal_steps(config)
        assert result.optimal_steps <= 50

    def test_higher_error_cost_more_steps(self):
        """Higher error cost → engine allocates more steps."""
        base = dict(
            strategy="economic",
            model_cost=ModelCost(
                input_per_m_tokens=15.0,
                output_per_m_tokens=75.0,
                cache_read_per_m_tokens=1.5,
                cache_hit_rate=0.9,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        low_error = StepBudgetConfig(error_cost_usd=10.0, **base)
        high_error = StepBudgetConfig(error_cost_usd=100.0, **base)
        low_result = calculate_optimal_steps(low_error)
        high_result = calculate_optimal_steps(high_error)
        assert high_result.optimal_steps >= low_result.optimal_steps

    def test_result_has_valid_fields(self):
        """All BudgetResult fields are populated."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=15.0,
                output_per_m_tokens=75.0,
                cache_read_per_m_tokens=1.5,
                cache_hit_rate=0.9,
            ),
            num_cases=50,
        )
        result = calculate_optimal_steps(config)
        assert result.optimal_steps > 0
        assert result.compute_cost_per_case >= 0
        assert 0 < result.expected_pass_rate <= 1.0
        assert result.expected_error_cost >= 0
        assert result.total_cost > 0
        assert result.strategy == "economic"


# ── Strategy resolver tests ──────────────────────────────────────────


class TestResolveStepBudget:
    def test_none_config(self):
        assert resolve_step_budget(None) is None

    def test_empty_config(self):
        assert resolve_step_budget({}) is None

    def test_fixed_strategy(self):
        result = resolve_step_budget({"strategy": "fixed", "max_steps": 15})
        assert result.optimal_steps == 15
        assert result.strategy == "fixed"

    def test_unlimited_strategy(self):
        result = resolve_step_budget({"strategy": "unlimited"})
        assert result.optimal_steps == 0
        assert result.strategy == "unlimited"

    def test_economic_strategy(self):
        result = resolve_step_budget({
            "strategy": "economic",
            "error_cost_usd": 40,
            "model_cost": {
                "input_per_m_tokens": 15.0,
                "output_per_m_tokens": 75.0,
                "cache_read_per_m_tokens": 1.5,
                "cache_hit_rate": 0.9,
            },
            "avg_tokens_per_step": {
                "input_new": 800,
                "input_cached": 2000,
                "output": 200,
            },
            "num_cases": 50,
        })
        assert result.strategy == "economic"
        assert result.optimal_steps > 0
        assert result.total_cost > 0

    def test_unknown_strategy_defaults_to_fixed(self):
        result = resolve_step_budget({"strategy": "banana", "max_steps": 10})
        assert result.optimal_steps == 10
        assert result.strategy == "fixed"


# ── Dynamic budgeting tests ──────────────────────────────────────────


class TestDynamicBudgeting:
    @pytest.fixture
    def base_result(self):
        return BudgetResult(
            optimal_steps=20,
            compute_cost_per_case=0.05,
            expected_pass_rate=0.85,
            expected_error_cost=300.0,
            total_cost=425.0,
            strategy="economic",
        )

    @pytest.fixture
    def config(self):
        return StepBudgetConfig(strategy="economic", clamp_min=5, clamp_max=50)

    def test_simple_case_fewer_steps(self, base_result, config):
        complexity = CaseComplexity(num_tools=1, has_dependencies=False)
        budget = estimate_case_budget(base_result, complexity, config)
        assert budget < base_result.optimal_steps

    def test_complex_case_more_steps(self, base_result, config):
        complexity = CaseComplexity(
            num_tools=6, has_dependencies=True, estimated_verifications=4
        )
        budget = estimate_case_budget(base_result, complexity, config)
        assert budget > base_result.optimal_steps

    def test_medium_case_base_steps(self, base_result, config):
        complexity = CaseComplexity(num_tools=3, has_dependencies=False)
        budget = estimate_case_budget(base_result, complexity, config)
        assert budget == base_result.optimal_steps

    def test_simple_case_respects_clamp_min(self, config):
        small_result = BudgetResult(
            optimal_steps=6,
            compute_cost_per_case=0.01,
            expected_pass_rate=0.5,
            expected_error_cost=1000.0,
            total_cost=1000.5,
            strategy="economic",
        )
        complexity = CaseComplexity(num_tools=1)
        budget = estimate_case_budget(small_result, complexity, config)
        assert budget >= config.clamp_min

    def test_complex_case_respects_clamp_max(self, config):
        big_result = BudgetResult(
            optimal_steps=45,
            compute_cost_per_case=0.10,
            expected_pass_rate=0.91,
            expected_error_cost=100.0,
            total_cost=600.0,
            strategy="economic",
        )
        complexity = CaseComplexity(
            num_tools=10, has_dependencies=True, estimated_verifications=5
        )
        budget = estimate_case_budget(big_result, complexity, config)
        assert budget <= config.clamp_max


# ── Schema validation tests ──────────────────────────────────────────


class TestStepBudgetSchema:
    def test_valid_fixed_config(self):
        from engine.schema import validate_flow

        data = {
            "flow": {
                "id": "test-budget",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "fixed",
                        "max_steps": 20,
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "echo"}
                ],
            }
        }
        result = validate_flow(data)
        assert result["flow"]["config"]["step_budget"]["strategy"] == "fixed"

    def test_valid_economic_config(self):
        from engine.schema import validate_flow

        data = {
            "flow": {
                "id": "test-budget",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "economic",
                        "max_cost_per_case_usd": 1.0,
                        "error_cost_usd": 40,
                        "model_cost": {
                            "input_per_m_tokens": 15.0,
                            "output_per_m_tokens": 75.0,
                            "cache_read_per_m_tokens": 1.5,
                            "cache_hit_rate": 0.9,
                        },
                        "avg_tokens_per_step": {
                            "input_new": 800,
                            "input_cached": 2000,
                            "output": 200,
                        },
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "echo"}
                ],
            }
        }
        result = validate_flow(data)
        sb = result["flow"]["config"]["step_budget"]
        assert sb["strategy"] == "economic"
        assert sb["model_cost"]["input_per_m_tokens"] == 15.0

    def test_valid_unlimited_config(self):
        from engine.schema import validate_flow

        data = {
            "flow": {
                "id": "test-budget",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "unlimited",
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "echo"}
                ],
            }
        }
        result = validate_flow(data)
        assert result["flow"]["config"]["step_budget"]["strategy"] == "unlimited"

    def test_invalid_strategy(self):
        from engine.schema import FlowValidationError, validate_flow

        data = {
            "flow": {
                "id": "test-budget",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "banana",
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "echo"}
                ],
            }
        }
        with pytest.raises(FlowValidationError):
            validate_flow(data)

    def test_dynamic_flag(self):
        from engine.schema import validate_flow

        data = {
            "flow": {
                "id": "test-budget",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "economic",
                        "dynamic": True,
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "echo"}
                ],
            }
        }
        result = validate_flow(data)
        assert result["flow"]["config"]["step_budget"]["dynamic"] is True


# ── Runner integration tests ─────────────────────────────────────────


class TestRunnerStepBudget:
    """Test that the runner respects step budget limits."""

    def test_fixed_budget_enforced(self, tmp_path):
        from engine.runner import FlowRunner
        from engine.state import SQLiteStateStore
        from engine.steps.tool_call import clear_tools, register_tool

        clear_tools()
        register_tool("counter", lambda inp: {"count": inp.get("n", 0) + 1})

        store = SQLiteStateStore(tmp_path / "test.db")
        runner = FlowRunner(store=store)

        # Flow with 5 steps but a fixed budget of 3
        flow_data = {
            "flow": {
                "id": "budget-test",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "fixed",
                        "max_steps": 3,
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "counter", "input": {"n": 1}},
                    {"id": "s2", "name": "S2", "type": "tool_call", "tool": "counter", "input": {"n": 2}},
                    {"id": "s3", "name": "S3", "type": "tool_call", "tool": "counter", "input": {"n": 3}},
                    {"id": "s4", "name": "S4", "type": "tool_call", "tool": "counter", "input": {"n": 4}},
                    {"id": "s5", "name": "S5", "type": "tool_call", "tool": "counter", "input": {"n": 5}},
                ],
            }
        }

        state = runner.run(flow_data=flow_data)
        assert state.status == "failed"
        assert "step_budget_exhausted" in state.error
        runner.close()
        clear_tools()

    def test_unlimited_budget_no_limit(self, tmp_path):
        from engine.runner import FlowRunner
        from engine.state import SQLiteStateStore
        from engine.steps.tool_call import clear_tools, register_tool

        clear_tools()
        register_tool("counter", lambda inp: {"count": inp.get("n", 0) + 1})

        store = SQLiteStateStore(tmp_path / "test.db")
        runner = FlowRunner(store=store)

        flow_data = {
            "flow": {
                "id": "unlimited-test",
                "version": "1.0",
                "config": {
                    "step_budget": {
                        "strategy": "unlimited",
                    }
                },
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "counter", "input": {"n": 1}},
                    {"id": "s2", "name": "S2", "type": "tool_call", "tool": "counter", "input": {"n": 2}},
                    {"id": "s3", "name": "S3", "type": "tool_call", "tool": "counter", "input": {"n": 3}},
                ],
            }
        }

        state = runner.run(flow_data=flow_data)
        assert state.status == "completed"
        runner.close()
        clear_tools()

    def test_no_budget_no_limit(self, tmp_path):
        """Without step_budget config, all steps run."""
        from engine.runner import FlowRunner
        from engine.state import SQLiteStateStore
        from engine.steps.tool_call import clear_tools, register_tool

        clear_tools()
        register_tool("counter", lambda inp: {"count": inp.get("n", 0) + 1})

        store = SQLiteStateStore(tmp_path / "test.db")
        runner = FlowRunner(store=store)

        flow_data = {
            "flow": {
                "id": "no-budget-test",
                "version": "1.0",
                "steps": [
                    {"id": "s1", "name": "S1", "type": "tool_call", "tool": "counter", "input": {"n": 1}},
                    {"id": "s2", "name": "S2", "type": "tool_call", "tool": "counter", "input": {"n": 2}},
                ],
            }
        }

        state = runner.run(flow_data=flow_data)
        assert state.status == "completed"
        runner.close()
        clear_tools()


# ── Specific calculation verification ────────────────────────────────


class TestSpecificCalculations:
    """Verify the math with known inputs."""

    def test_opus_calculation(self):
        """Opus 4.6 with 50 bank domain cases.

        Known data points:
          10 steps → 64% pass → high error cost
          20 steps → ~85% pass → moderate error cost
          25 steps → ~88% pass → lower error cost (sweet spot)
        """
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=15.0,
                output_per_m_tokens=75.0,
                cache_read_per_m_tokens=1.5,
                cache_hit_rate=0.9,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        result = calculate_optimal_steps(config)

        # Verify the pass rate at the calibration point
        assert abs(pass_rate(10) - 0.64) < 0.01

        # At the optimal point, total cost should be lower than at 10 steps
        cost_at_10 = (
            50 * cumulative_compute_cost(10, config)
            + (1 - pass_rate(10)) * 50 * 40
        )
        assert result.total_cost < cost_at_10

        # Optimal should be in reasonable range for Opus pricing
        assert 10 <= result.optimal_steps <= 35

    def test_gpt5_calculation(self):
        """GPT-5 (hypothetical mid-range pricing)."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=10.0,
                output_per_m_tokens=30.0,
                cache_read_per_m_tokens=2.5,
                cache_hit_rate=0.5,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        result = calculate_optimal_steps(config)
        # Mid-range pricing should give mid-range steps
        assert 10 <= result.optimal_steps <= 40

    def test_local_9b_calculation(self):
        """Local 9B model — $0/step → 30 steps (latency-limited)."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(),  # All zeros
            num_cases=50,
        )
        result = calculate_optimal_steps(config)
        assert result.optimal_steps == DEFAULT_FREE_MODEL_STEPS
        assert result.compute_cost_per_case == 0.0

    def test_total_cost_formula(self):
        """Manually verify total_cost = cases * compute + error."""
        config = StepBudgetConfig(
            strategy="economic",
            error_cost_usd=40.0,
            model_cost=ModelCost(
                input_per_m_tokens=15.0,
                output_per_m_tokens=75.0,
                cache_read_per_m_tokens=1.5,
                cache_hit_rate=0.9,
            ),
            avg_tokens_per_step=TokensPerStep(
                input_new=800,
                input_cached=2000,
                output=200,
            ),
            num_cases=50,
        )
        result = calculate_optimal_steps(config)
        n = result.optimal_steps

        # Recalculate manually
        cc = cumulative_compute_cost(n, config)
        pr = pass_rate(n, config.max_rate)
        expected_total = 50 * cc + (1 - pr) * 50 * 40

        assert abs(result.total_cost - expected_total) < 0.001
        assert abs(result.compute_cost_per_case - cc) < 0.0001
        assert abs(result.expected_pass_rate - pr) < 0.0001

"""Economic step budget calculator for Appleseed Flow Engine.

Given model pricing and error cost, finds the optimal step limit that
minimizes total cost = compute_cost(N) + error_cost(N).

The key insight: each additional step has increasing marginal compute cost
(because conversation history grows) but decreasing marginal error reduction
(diminishing returns on pass rate). The optimal N is where these cross.

Pass rate model: pass_rate(n) = max_rate * (1 - e^(-k * n))
  - Calibrated from SOPBench bank domain: 10 steps → 64% pass rate
  - max_rate ~= 0.92 (empirical ceiling from best runs)

Cost model: each step's input includes all prior conversation history,
  so input tokens grow linearly with step number.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("appleseed_flow.budget")

# ── Constants ────────────────────────────────────────────────────────

DEFAULT_MAX_RATE = 0.92       # Empirical pass rate ceiling
DEFAULT_CLAMP_MIN = 5         # Minimum steps regardless of economics
DEFAULT_CLAMP_MAX = 50        # Maximum steps regardless of economics
DEFAULT_FREE_MODEL_STEPS = 30 # Default for local/free models ($0 cost)

# Calibration point from SOPBench bank domain data
CALIBRATION_STEPS = 10
CALIBRATION_PASS_RATE = 0.64


# ── Data classes ─────────────────────────────────────────────────────

@dataclass
class ModelCost:
    """Per-token pricing for an LLM."""
    input_per_m_tokens: float = 0.0     # $/M input tokens
    output_per_m_tokens: float = 0.0    # $/M output tokens
    cache_read_per_m_tokens: float = 0.0  # $/M cached input tokens
    cache_hit_rate: float = 0.0         # Fraction of input that hits cache


@dataclass
class TokensPerStep:
    """Average token counts per step."""
    input_new: int = 800       # New (uncached) input tokens per step
    input_cached: int = 2000   # Cached input tokens per step
    output: int = 200          # Output tokens per step


@dataclass
class StepBudgetConfig:
    """Full step budget configuration."""
    strategy: str = "fixed"                  # fixed | economic | unlimited
    max_steps: int = 20                      # For fixed strategy
    max_cost_per_case_usd: float = 1.0       # For economic strategy
    error_cost_usd: float = 40.0             # Cost of a single case failure
    model_cost: ModelCost = field(default_factory=ModelCost)
    avg_tokens_per_step: TokensPerStep = field(default_factory=TokensPerStep)
    dynamic: bool = False                    # Per-case complexity adjustment
    max_rate: float = DEFAULT_MAX_RATE       # Pass rate ceiling
    clamp_min: int = DEFAULT_CLAMP_MIN
    clamp_max: int = DEFAULT_CLAMP_MAX
    num_cases: int = 1                       # Number of cases in the batch

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "StepBudgetConfig":
        """Parse from YAML config dict."""
        model_cost_raw = d.get("model_cost", {})
        model_cost = ModelCost(
            input_per_m_tokens=model_cost_raw.get("input_per_m_tokens", 0.0),
            output_per_m_tokens=model_cost_raw.get("output_per_m_tokens", 0.0),
            cache_read_per_m_tokens=model_cost_raw.get("cache_read_per_m_tokens", 0.0),
            cache_hit_rate=model_cost_raw.get("cache_hit_rate", 0.0),
        )

        tokens_raw = d.get("avg_tokens_per_step", {})
        tokens = TokensPerStep(
            input_new=tokens_raw.get("input_new", 800),
            input_cached=tokens_raw.get("input_cached", 2000),
            output=tokens_raw.get("output", 200),
        )

        return cls(
            strategy=d.get("strategy", "fixed"),
            max_steps=d.get("max_steps", 20),
            max_cost_per_case_usd=d.get("max_cost_per_case_usd", 1.0),
            error_cost_usd=d.get("error_cost_usd", 40.0),
            model_cost=model_cost,
            avg_tokens_per_step=tokens,
            dynamic=d.get("dynamic", False),
            max_rate=d.get("max_rate", DEFAULT_MAX_RATE),
            clamp_min=d.get("clamp_min", DEFAULT_CLAMP_MIN),
            clamp_max=d.get("clamp_max", DEFAULT_CLAMP_MAX),
            num_cases=d.get("num_cases", 1),
        )


@dataclass
class BudgetResult:
    """Result of the economic budget calculation."""
    optimal_steps: int
    compute_cost_per_case: float   # $ per case at optimal N
    expected_pass_rate: float      # Pass rate at optimal N
    expected_error_cost: float     # Total error cost across all cases
    total_cost: float              # compute + error across all cases
    strategy: str                  # Which strategy produced this

    def summary(self) -> str:
        """Human-readable summary for logging."""
        return (
            f"Economic budget: {self.optimal_steps} steps "
            f"(compute: ${self.compute_cost_per_case:.4f}/case, "
            f"pass rate: {self.expected_pass_rate:.1%}, "
            f"error cost: ${self.expected_error_cost:.2f}, "
            f"total: ${self.total_cost:.2f})"
        )


# ── Pass rate model ──────────────────────────────────────────────────

def _calibrate_k(max_rate: float = DEFAULT_MAX_RATE) -> float:
    """Derive the exponential decay constant k from the calibration point.

    pass_rate(n) = max_rate * (1 - e^(-k * n))

    Given: pass_rate(10) = 0.64, max_rate = 0.92
    Solve: 0.64 = 0.92 * (1 - e^(-10k))
           e^(-10k) = 1 - 0.64/0.92
           k = -ln(1 - 0.64/0.92) / 10
    """
    ratio = CALIBRATION_PASS_RATE / max_rate
    if ratio >= 1.0:
        # Edge case: calibration rate >= max rate — very steep curve
        return 1.0
    return -math.log(1.0 - ratio) / CALIBRATION_STEPS


def pass_rate(n: int, max_rate: float = DEFAULT_MAX_RATE) -> float:
    """Estimated pass rate after n steps.

    Uses exponential saturation: pass_rate(n) = max_rate * (1 - e^(-k*n))
    Calibrated from SOPBench bank domain: 10 steps → 64%.
    """
    if n <= 0:
        return 0.0
    k = _calibrate_k(max_rate)
    return max_rate * (1.0 - math.exp(-k * n))


# ── Cost model ───────────────────────────────────────────────────────

def step_cost(step_num: int, config: StepBudgetConfig) -> float:
    """Compute cost of a single step (1-indexed).

    Input grows linearly with step number because conversation history
    accumulates. At step i, we have ~i * avg_tokens of history as input.

    For step i:
      - New input tokens: base_new + (i-1) * output  (prior outputs become input)
      - Cached input tokens: base_cached * i          (grows with context)
      - Output tokens: constant per step

    Cost = (new_input * input_price + cached_input * cache_price + output * output_price) / 1M
    """
    mc = config.model_cost
    tp = config.avg_tokens_per_step

    # New (uncached) input: base + accumulated output from prior steps
    new_input = tp.input_new + (step_num - 1) * tp.output * (1.0 - mc.cache_hit_rate)

    # Cached input: grows with conversation history
    cached_input = tp.input_cached * mc.cache_hit_rate * step_num

    # Output: constant per step
    output = tp.output

    cost = (
        new_input * mc.input_per_m_tokens
        + cached_input * mc.cache_read_per_m_tokens
        + output * mc.output_per_m_tokens
    ) / 1_000_000

    return cost


def cumulative_compute_cost(n: int, config: StepBudgetConfig) -> float:
    """Total compute cost for steps 1..n."""
    return sum(step_cost(i, config) for i in range(1, n + 1))


# ── Optimizer ────────────────────────────────────────────────────────

def _is_free_model(config: StepBudgetConfig) -> bool:
    """Check if the model has zero marginal cost."""
    mc = config.model_cost
    return (
        mc.input_per_m_tokens == 0.0
        and mc.output_per_m_tokens == 0.0
        and mc.cache_read_per_m_tokens == 0.0
    )


def calculate_optimal_steps(config: StepBudgetConfig) -> BudgetResult:
    """Find the step count that minimizes total cost.

    total_cost(N) = num_cases * compute_cost(N) + (1 - pass_rate(N)) * num_cases * error_cost

    For free/local models ($0 compute), returns DEFAULT_FREE_MODEL_STEPS (30)
    since there's no marginal compute cost — only latency limits the optimum.

    Returns a BudgetResult with the optimal N clamped to [clamp_min, clamp_max].
    """
    num_cases = max(config.num_cases, 1)
    max_rate = config.max_rate

    # Special case: free model — no compute cost, maximize pass rate
    # within reasonable latency bounds
    if _is_free_model(config):
        n = min(DEFAULT_FREE_MODEL_STEPS, config.clamp_max)
        n = max(n, config.clamp_min)
        pr = pass_rate(n, max_rate)
        error_cost = (1.0 - pr) * num_cases * config.error_cost_usd
        return BudgetResult(
            optimal_steps=n,
            compute_cost_per_case=0.0,
            expected_pass_rate=pr,
            expected_error_cost=error_cost,
            total_cost=error_cost,
            strategy="economic",
        )

    # Search over the clamped range for minimum total cost
    best_n = config.clamp_min
    best_total = float("inf")

    for n in range(config.clamp_min, config.clamp_max + 1):
        cc = cumulative_compute_cost(n, config)
        pr = pass_rate(n, max_rate)
        error = (1.0 - pr) * num_cases * config.error_cost_usd
        total = num_cases * cc + error

        if total < best_total:
            best_total = total
            best_n = n

    cc_final = cumulative_compute_cost(best_n, config)
    pr_final = pass_rate(best_n, max_rate)
    error_final = (1.0 - pr_final) * num_cases * config.error_cost_usd

    return BudgetResult(
        optimal_steps=best_n,
        compute_cost_per_case=cc_final,
        expected_pass_rate=pr_final,
        expected_error_cost=error_final,
        total_cost=num_cases * cc_final + error_final,
        strategy="economic",
    )


# ── Dynamic per-case budgeting ───────────────────────────────────────

@dataclass
class CaseComplexity:
    """Estimated complexity of a single case."""
    num_tools: int = 1              # Number of distinct tools needed
    has_dependencies: bool = False  # Tools have ordering dependencies
    estimated_verifications: int = 1  # Number of verification steps expected


def estimate_case_budget(
    base_budget: BudgetResult,
    complexity: CaseComplexity,
    config: StepBudgetConfig,
) -> int:
    """Adjust step budget for a specific case based on complexity.

    Simple case (1-2 tools, no deps): 60% of base budget
    Medium case (3-4 tools): 100% of base budget
    Complex case (5+ tools with deps): 140% of base budget, capped at clamp_max

    The total budget across all cases should approximate the economic optimum.
    """
    base = base_budget.optimal_steps

    if complexity.num_tools <= 2 and not complexity.has_dependencies:
        # Simple case — fewer steps needed
        multiplier = 0.6
    elif complexity.num_tools >= 5 or (
        complexity.has_dependencies and complexity.estimated_verifications >= 3
    ):
        # Complex case — more steps needed
        multiplier = 1.4
    else:
        # Medium case — use base budget
        multiplier = 1.0

    adjusted = int(round(base * multiplier))
    return max(config.clamp_min, min(adjusted, config.clamp_max))


# ── Strategy resolver ────────────────────────────────────────────────

def resolve_step_budget(config_dict: dict[str, Any]) -> BudgetResult | None:
    """Resolve the step budget from a flow's config.step_budget dict.

    Returns None if no step_budget is configured.
    Returns BudgetResult for all strategies.
    """
    if not config_dict:
        return None

    config = StepBudgetConfig.from_dict(config_dict)

    if config.strategy == "unlimited":
        return BudgetResult(
            optimal_steps=0,  # 0 = no limit
            compute_cost_per_case=0.0,
            expected_pass_rate=0.0,
            expected_error_cost=0.0,
            total_cost=0.0,
            strategy="unlimited",
        )

    if config.strategy == "fixed":
        return BudgetResult(
            optimal_steps=config.max_steps,
            compute_cost_per_case=0.0,
            expected_pass_rate=pass_rate(config.max_steps, config.max_rate),
            expected_error_cost=0.0,
            total_cost=0.0,
            strategy="fixed",
        )

    if config.strategy == "economic":
        result = calculate_optimal_steps(config)
        logger.info(result.summary())
        return result

    logger.warning("Unknown step_budget strategy: %s, defaulting to fixed", config.strategy)
    return BudgetResult(
        optimal_steps=config.max_steps,
        compute_cost_per_case=0.0,
        expected_pass_rate=0.0,
        expected_error_cost=0.0,
        total_cost=0.0,
        strategy="fixed",
    )

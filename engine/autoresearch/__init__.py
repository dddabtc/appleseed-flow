"""Autoresearch inner loop for Appleseed Flow.

Modules:
    inner_loop          — Round orchestration (smoke → poc → full)
    acceptance_gates    — Three-outcome gate logic (ACCEPT/REJECT/EXPLORE)
    failure_classifier  — Categorize SOPBench failures
    evaluate_fn         — Glue between autoresearch loop and SOPBench evaluation
    hypothesis_selector — LLM-guided hypothesis selection
    llm_utils           — LLM calling helpers, usage tracking, cost estimation
"""

from engine.autoresearch.inner_loop import InnerLoop, RoundResult, ExperimentState
from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition
from engine.autoresearch.failure_classifier import classify_failure, classify_batch, FAILURE_CATEGORIES
from engine.autoresearch.evaluate_fn import EvaluateFn, make_evaluate_fn
from engine.autoresearch.hypothesis_selector import select_hypothesis
from engine.autoresearch.llm_utils import LLMPricing

__all__ = [
    "InnerLoop",
    "RoundResult",
    "ExperimentState",
    "GateDecision",
    "acceptance_gate",
    "check_stop_condition",
    "classify_failure",
    "classify_batch",
    "FAILURE_CATEGORIES",
    "EvaluateFn",
    "make_evaluate_fn",
    "select_hypothesis",
    "LLMPricing",
]

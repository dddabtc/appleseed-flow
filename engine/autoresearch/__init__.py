"""Autoresearch inner loop for Atlas Flow.

Modules:
    inner_loop          — Round orchestration (smoke → poc → full)
    acceptance_gates    — Three-outcome gate logic (ACCEPT/REJECT/EXPLORE)
    failure_classifier  — Categorize SOPBench failures
    evaluate_fn         — Glue between autoresearch loop and SOPBench evaluation
"""

from engine.autoresearch.inner_loop import InnerLoop, RoundResult, ExperimentState
from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition
from engine.autoresearch.failure_classifier import classify_failure, classify_batch, FAILURE_CATEGORIES
from engine.autoresearch.evaluate_fn import EvaluateFn, make_evaluate_fn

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
]

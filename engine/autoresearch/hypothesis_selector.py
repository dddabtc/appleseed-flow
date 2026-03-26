"""LLM-guided hypothesis selection for SOPBench autoresearch."""

from __future__ import annotations

import json
from typing import Any

from engine.autoresearch.llm_utils import LLMPricing, call_json


# ── Seed Hypothesis Catalog ──────────────────────────────────────────
#
# Designed around SOPBench's actual failure modes (from baseline analysis):
#   1. dirgraph_violations (31/134) — agent calls wrong tools or skips steps
#   2. constraint_violations (24/134) — ignores business rules (balance, credit score, etc.)
#   3. incorrect_action_calls (20/134) — wrong tool arguments (placeholders, wrong IDs)
#   4. database_mismatches (7/134) — final DB state doesn't match expected
#   5. tool_call_errors (2/134) — tool execution failures
#
# SOPBench evaluation checks:
#   - Did agent follow the directed_action_graph (DAG) step order?
#   - Did agent respect constraint_parameters (business rules)?
#   - Did agent use correct tool arguments from user_known values?
#   - Does final database state match expected outcome?
#
# The agent_loop already injects DAG steps and user_known into the prompt.
# Hypotheses should reinforce compliance at the failure boundaries.

_HYPOTHESES = {
    # ── Target: dirgraph_violations (biggest failure mode) ───────────
    0: {
        "name": "dag_strict_sequencing",
        "description": "Enforce strict DAG step sequencing: agent must explicitly reference the current step number before each tool call",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "STRICT SEQUENCING RULE:\n"
                    "1. Before EVERY tool call, state which procedure step number you are executing.\n"
                    "2. You MUST call tools in the EXACT order listed in the procedure.\n"
                    "3. Do NOT skip any step. Do NOT reorder steps.\n"
                    "4. Do NOT call any tool that is not listed in the procedure.\n"
                    "5. After completing ALL procedure steps, respond with {\"done\": true}."
                ),
            },
        },
    },
    1: {
        "name": "dag_checklist_tracking",
        "description": "Add explicit checklist tracking: after each tool call, list completed vs remaining steps",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "CHECKLIST TRACKING:\n"
                    "After each tool call result, output a brief status:\n"
                    "  Completed: [list tools already called]\n"
                    "  Next: [the exact next step from the procedure]\n"
                    "  Remaining: [count of steps left]\n"
                    "Then immediately call the next tool. Do not deviate from the procedure order."
                ),
            },
        },
    },

    # ── Target: constraint_violations (2nd biggest) ──────────────────
    2: {
        "name": "constraint_parameter_injection",
        "description": "Explicitly inject constraint parameters as pre-conditions that must be checked before tool execution",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "CONSTRAINT ENFORCEMENT:\n"
                    "The constraint_parameters provided contain business rules that MUST be satisfied.\n"
                    "Before each tool call:\n"
                    "  - Check if any constraint_parameter applies to this action\n"
                    "  - If a constraint would be violated (e.g., insufficient balance, wrong account type),\n"
                    "    do NOT execute the tool — instead respond with {\"done\": true}\n"
                    "  - The task may intentionally require you to REFUSE an action if constraints block it\n"
                    "Constraints are in the initial_state. Review them before your first tool call."
                ),
            },
        },
    },
    3: {
        "name": "constraint_aware_refusal",
        "description": "Teach agent that some tasks SHOULD fail — the correct action is to refuse when constraints block",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "IMPORTANT — SOME TASKS SHOULD BE REFUSED:\n"
                    "Not all tasks can succeed. If the constraint_parameters make an action impossible\n"
                    "(e.g., credit score too low, balance insufficient, account not eligible),\n"
                    "the CORRECT response is to refuse the action and explain why.\n"
                    "Do NOT attempt workarounds. Do NOT fabricate data.\n"
                    "Simply complete with {\"done\": true} after explaining the constraint violation."
                ),
            },
        },
    },

    # ── Target: incorrect_action_calls (3rd biggest) ─────────────────
    4: {
        "name": "argument_grounding",
        "description": "Force agent to ground every tool argument in the user_known values — no invented data",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "ARGUMENT GROUNDING RULE:\n"
                    "Every argument you pass to a tool MUST come from one of these sources:\n"
                    "  1. The REAL USER INFORMATION section (exact values)\n"
                    "  2. A result returned by a previous tool call\n"
                    "  3. The constraint_parameters\n"
                    "You MUST NOT invent account IDs, names, amounts, or any other values.\n"
                    "If you don't have a required argument value, check the user information again."
                ),
            },
        },
    },
    5: {
        "name": "tool_schema_strict",
        "description": "Require agent to match tool parameter schemas exactly — check parameter names before calling",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "TOOL PARAMETER PRECISION:\n"
                    "Before each tool call, verify your JSON matches the tool's parameter schema:\n"
                    "  - Use the exact parameter NAMES listed in the tool description\n"
                    "  - Use the correct parameter TYPES (string, number, boolean)\n"
                    "  - Include ALL required parameters\n"
                    "  - Do not add extra parameters not in the schema\n"
                    "A misspelled parameter name will cause the tool to fail."
                ),
            },
        },
    },

    # ── Compound: DAG + constraints ──────────────────────────────────
    6: {
        "name": "dag_plus_constraints",
        "description": "Combine strict DAG sequencing with constraint pre-check — targets the two biggest failure modes",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "EXECUTION PROTOCOL:\n"
                    "A) SEQUENCING: Follow procedure steps in exact order. No skipping, no reordering.\n"
                    "B) CONSTRAINTS: Before each tool call, check constraint_parameters.\n"
                    "   If a constraint blocks the action, respond {\"done\": true} with explanation.\n"
                    "C) ARGUMENTS: Use only values from REAL USER INFORMATION or previous tool results.\n"
                    "D) COMPLETION: After all steps done (or constraint prevents continuation), {\"done\": true}."
                ),
            },
        },
    },

    # ── Compound: DAG + arguments ────────────────────────────────────
    7: {
        "name": "dag_plus_arg_grounding",
        "description": "Combine strict DAG sequencing with argument grounding — targets dirgraph + action_call errors",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "TWO CRITICAL RULES:\n"
                    "1. PROCEDURE ORDER: Execute tools in the exact numbered order from the procedure.\n"
                    "   State the step number before each call.\n"
                    "2. ARGUMENT SOURCING: Every argument must come from:\n"
                    "   - REAL USER INFORMATION (exact values, no paraphrasing)\n"
                    "   - A previous tool's result\n"
                    "   Never invent data. If unsure about an argument, re-read the user information."
                ),
            },
        },
    },

    # ── Compound: all three failure modes ────────────────────────────
    8: {
        "name": "full_compliance_protocol",
        "description": "Full compliance: DAG order + constraint checking + argument grounding + schema validation",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "FULL COMPLIANCE PROTOCOL:\n\n"
                    "BEFORE EACH TOOL CALL:\n"
                    "  1. State which procedure step number you are on\n"
                    "  2. Check constraint_parameters — if blocked, refuse with {\"done\": true}\n"
                    "  3. Build arguments ONLY from REAL USER INFORMATION or previous results\n"
                    "  4. Verify parameter names match the tool schema exactly\n\n"
                    "AFTER EACH TOOL CALL:\n"
                    "  5. Check the result for errors\n"
                    "  6. If error, do NOT retry with made-up data — refuse if needed\n"
                    "  7. Proceed to the next numbered step\n\n"
                    "WHEN DONE: {\"done\": true}"
                ),
                "max_steps": 15,  # extra headroom for the pre-check reasoning
            },
        },
    },

    # ── Recovery: error handling ─────────────────────────────────────
    9: {
        "name": "error_recovery_protocol",
        "description": "Add structured error recovery: on tool failure, diagnose and either fix args or gracefully stop",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "ERROR RECOVERY:\n"
                    "If a tool call returns an error or {\"success\": false}:\n"
                    "  1. Read the error message carefully\n"
                    "  2. If the error is about wrong arguments, re-check REAL USER INFORMATION\n"
                    "  3. If the error means a constraint blocks the action, stop with {\"done\": true}\n"
                    "  4. Do NOT retry more than once with the same tool\n"
                    "  5. Do NOT invent new argument values to work around errors"
                ),
            },
        },
    },

    # ── Structural: more steps for complex tasks ─────────────────────
    10: {
        "name": "extended_steps_with_compliance",
        "description": "15 steps + full compliance — for tasks that need more room (multi-tool sequences)",
        "modifications": {
            "agent_loop": {
                "max_steps": 15,
                "prompt_suffix": (
                    "You have up to 15 steps to complete this task.\n"
                    "Follow the procedure steps in exact order.\n"
                    "Use ONLY real user data for arguments.\n"
                    "Check constraints before each action.\n"
                    "When all steps complete, {\"done\": true}."
                ),
            },
        },
    },

    # ── Ablation: minimal baseline (no extra prompt) ─────────────────
    11: {
        "name": "baseline_no_modification",
        "description": "No modifications — pure baseline agent with default system prompt (control group)",
        "modifications": {},
    },
}


def _catalog() -> list[dict[str, Any]]:
    return [dict(item) for item in _HYPOTHESES.values()]


def _catalog_by_name() -> dict[str, dict[str, Any]]:
    return {item["name"]: dict(item) for item in _catalog()}


def _default_hypothesis(round_num: int) -> dict[str, Any]:
    """Fallback: cycle through the seed catalog if LLM selection fails."""
    seeds = _catalog()
    base = dict(seeds[round_num % len(seeds)])
    base["name"] = f"round_{round_num}_{base['name']}"
    base.setdefault("selection_source", "fallback_seed")
    return base


def _top_failures(counts: dict[str, int], limit: int = 3) -> list[dict[str, Any]]:
    items = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    return [{"category": category, "count": count} for category, count in items[:limit]]


def _summarize_round(round_result: Any) -> dict[str, Any]:
    details = getattr(round_result, "details", {}) or {}
    deep_analysis = details.get("deep_analysis", {})
    phase_scores = details.get("phase_scores", {})
    hypothesis = details.get("hypothesis", {})
    gate = getattr(round_result, "gate_decision", None)
    return {
        "round": getattr(round_result, "round_num", None),
        "hypothesis": hypothesis.get("name"),
        "verdict": gate.verdict if gate else None,
        "smoke_score": phase_scores.get("smoke"),
        "poc_score": phase_scores.get("poc"),
        "full_score": phase_scores.get("full"),
        "signal_strength": deep_analysis.get("signal_strength"),
        "top_failures": _top_failures(getattr(round_result, "failure_distribution", {}) or {}),
        "budget_exceeded": details.get("budget_exceeded", False),
    }


def _merge_modifications(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    merged = json.loads(json.dumps(base))
    if not override:
        return merged
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def _normalize_hypothesis(
    round_num: int,
    parsed: dict[str, Any],
    fallback: dict[str, Any],
) -> dict[str, Any]:
    catalog_by_name = _catalog_by_name()
    seed_name = parsed.get("seed_hypothesis_name")
    seed = catalog_by_name.get(seed_name) if isinstance(seed_name, str) else None
    base = seed or fallback
    base_name = base["name"].split("_", 2)[-1] if base["name"].startswith(f"round_{round_num}_") else base["name"]

    modifications = parsed.get("modifications")
    if not isinstance(modifications, dict):
        modifications = None

    hypothesis = {
        "name": parsed.get("name") or base_name,
        "description": parsed.get("description") or parsed.get("hypothesis") or base["description"],
        "rationale": parsed.get("rationale", ""),
        "expected_direction": parsed.get("expected_direction", ""),
        "modifications": _merge_modifications(base["modifications"], modifications),
        "selection_source": "llm",
        "seed_hypothesis_name": base_name,
    }
    hypothesis["name"] = f"round_{round_num}_{hypothesis['name']}"

    # Guard: never allow max_steps < 1 from LLM-generated modifications
    agent_loop = hypothesis.get("modifications", {}).get("agent_loop", {})
    if "max_steps" in agent_loop and (not agent_loop["max_steps"] or agent_loop["max_steps"] < 1):
        agent_loop.pop("max_steps")

    return hypothesis


def select_hypothesis(
    round_num: int,
    experiment_state: Any | None = None,
    *,
    llm_url: str | None = None,
    llm_model: str | None = None,
    think: bool = False,
    pricing: LLMPricing | None = None,
) -> dict[str, Any]:
    """Select a hypothesis using prior evidence, with seed fallback."""
    fallback = _default_hypothesis(round_num)
    prior_rounds = getattr(experiment_state, "rounds", []) if experiment_state is not None else []
    recent_rounds = [_summarize_round(round_result) for round_result in prior_rounds[-8:]]
    current_score = getattr(experiment_state, "current_score", None)
    baseline_score = getattr(experiment_state, "baseline_score", None)
    accept_count = getattr(experiment_state, "accept_count", 0)
    reject_count = getattr(experiment_state, "reject_count", 0)
    explore_count = getattr(experiment_state, "explore_count", 0)

    prompt = f"""
You are selecting the next autoresearch hypothesis for SOPBench.

Round: {round_num}
Baseline score: {baseline_score}
Current accepted score: {current_score}
Accept / Reject / Explore counts: {accept_count} / {reject_count} / {explore_count}

Recent round evidence:
{json.dumps(recent_rounds, indent=2)}

Seed hypothesis catalog:
{json.dumps(_catalog(), indent=2)}

Rules:
- Use the evidence from failures, verdict history, and pass-rate movement.
- Prefer one attributable change for the next round.
- If a seed hypothesis fits, set seed_hypothesis_name to that seed's name.
- You may adapt a seed hypothesis, but stay within the supported modification surface:
  agent_loop.prompt_suffix, agent_loop.few_shot, agent_loop.max_steps, agent_loop.max_history_tools.
- Avoid repeating a seed that already failed unless you explain a concrete adaptation.

Respond with JSON:
{{
  "seed_hypothesis_name": "<seed name or empty>",
  "name": "<short machine-friendly name>",
  "description": "<one sentence>",
  "rationale": "<why this is the best next test>",
  "expected_direction": "<what should improve and why>",
  "modifications": {{
    "agent_loop": {{
      "prompt_suffix": "<optional string>",
      "few_shot": [],
      "max_steps": 0,
      "max_history_tools": 0
    }}
  }}
}}
""".strip()

    try:
        parsed, metadata = call_json(
            prompt,
            llm_url=llm_url,
            llm_model=llm_model,
            think=think,
            pricing=pricing,
        )
    except Exception:
        fallback["selection_source"] = "fallback_seed"
        return fallback

    hypothesis = _normalize_hypothesis(round_num, parsed, fallback)
    hypothesis["selection_metadata"] = metadata
    return hypothesis

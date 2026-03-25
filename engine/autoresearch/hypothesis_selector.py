"""LLM-guided hypothesis selection for SOPBench autoresearch."""

from __future__ import annotations

import json
from typing import Any

from engine.autoresearch.llm_utils import LLMPricing, call_json


_HYPOTHESES = {
    0: {
        "name": "prompt_step_by_step",
        "description": "Add explicit step-by-step reminder + tool result verification in agent prompt",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "IMPORTANT: After each tool call, verify the result before proceeding to the next step. "
                    "If a tool returns an error, try to fix it before continuing."
                ),
            },
        },
    },
    1: {
        "name": "few_shot_examples",
        "description": "Add a correct tool call example to the system prompt",
        "modifications": {
            "agent_loop": {
                "few_shot": [
                    {"role": "assistant", "content": '{"tool": "check_balance", "args": {"account_id": "checking_001"}}'},
                    {"role": "tool", "content": '{"success": true, "balance": 5000.0}'},
                    {"role": "assistant", "content": '{"tool": "transfer_funds", "args": {"from_account": "checking_001", "to_account": "savings_001", "amount": 100}}'},
                    {"role": "tool", "content": '{"success": true, "new_balance": 4900.0}'},
                ],
            },
        },
    },
    2: {
        "name": "max_steps_15",
        "description": "Increase agent loop max_steps from 10 to 15 for longer tasks",
        "modifications": {"agent_loop": {"max_steps": 15}},
    },
    3: {
        "name": "strict_json_prompt",
        "description": "Emphasize strict JSON output format to reduce parse failures",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "CRITICAL: Your response MUST be a valid JSON object and nothing else. "
                    'Format: {"tool": "name", "args": {"key": "value"}} or {"done": true}. '
                    "No explanation, no markdown, no code blocks. Just raw JSON."
                ),
            },
        },
    },
    4: {
        "name": "compact_history",
        "description": "Only keep last 3 tool results in conversation history to reduce token growth",
        "modifications": {"agent_loop": {"max_history_tools": 3}},
    },
    5: {
        "name": "prompt_plus_strict",
        "description": "Combine step-by-step reminder with strict JSON format",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "After each tool call, verify the result. If there is an error, fix it. "
                    'Respond with ONLY raw JSON: {"tool": "name", "args": {...}} or {"done": true}.'
                ),
            },
        },
    },
    6: {
        "name": "dirgraph_enforcement",
        "description": "Inject DAG steps as explicit procedure in system prompt",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "You MUST follow the numbered procedure steps in exact order. "
                    "Do not skip steps or call tools out of sequence. "
                    "After each step, confirm success before proceeding."
                ),
            },
        },
    },
    7: {
        "name": "constraint_first",
        "description": "Add constraint checking reminders before each tool call",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "CONSTRAINT: Before each tool call, verify that all required arguments are set correctly. "
                    "Double-check account IDs, amounts, and other parameters against the real user information provided."
                ),
            },
        },
    },
    8: {
        "name": "action_validation",
        "description": "Add tool argument validation step",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "VALIDATION: After selecting a tool, mentally check each argument before outputting JSON. "
                    "Ensure no placeholder values are used — only real user data from the information provided."
                ),
            },
        },
    },
    9: {
        "name": "two_step_tool",
        "description": "Break complex tools into verify-then-execute pattern",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "For each tool call, follow a two-step pattern: "
                    "1) Announce what you are about to do and why. "
                    "2) Call the tool with validated arguments. "
                    "This helps catch errors before execution."
                ),
            },
        },
    },
    10: {
        "name": "prompt_plus_few_shot",
        "description": "Combine prompt_suffix with few-shot examples",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "IMPORTANT: Verify each tool result before proceeding. "
                    "If a tool returns an error, diagnose and fix the issue."
                ),
                "few_shot": [
                    {"role": "assistant", "content": '{"tool": "check_balance", "args": {"account_id": "checking_001"}}'},
                    {"role": "tool", "content": '{"success": true, "balance": 5000.0}'},
                ],
            },
        },
    },
    11: {
        "name": "all_modifications",
        "description": "Combine best modifications: prompt + few_shot + compact_history + max_steps",
        "modifications": {
            "agent_loop": {
                "prompt_suffix": (
                    "CRITICAL: Follow each step exactly. Verify tool results. "
                    "Use only real user data. Respond with raw JSON only."
                ),
                "few_shot": [
                    {"role": "assistant", "content": '{"tool": "check_balance", "args": {"account_id": "checking_001"}}'},
                    {"role": "tool", "content": '{"success": true, "balance": 5000.0}'},
                ],
                "max_history_tools": 3,
                "max_steps": 15,
            },
        },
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

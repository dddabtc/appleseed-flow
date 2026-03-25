"""Hypothesis selector for SOPBench autoresearch.

Provides hypothesis dicts that describe engine modifications to test
in each autoresearch round. Extensible for future hypothesis types.

Usage:
    from engine.autoresearch.hypothesis_selector import select_hypothesis
    hypothesis = select_hypothesis(round_num=0, experiment_state=loop.state)
"""

from __future__ import annotations

from typing import Any


# ── Hypothesis catalog ────────────────────────────────────────────────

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
        "modifications": {
            "agent_loop": {
                "max_steps": 15,
            },
        },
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
        "modifications": {
            "agent_loop": {
                "max_history_tools": 3,
            },
        },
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


def _default_hypothesis(round_num: int) -> dict[str, Any]:
    """Fallback: cycle through base hypotheses for rounds beyond catalog."""
    idx = round_num % len(_HYPOTHESES)
    base = dict(list(_HYPOTHESES.values())[idx])
    base["name"] = f"round_{round_num}_{base['name']}"
    return base


def select_hypothesis(
    round_num: int,
    experiment_state: Any | None = None,
) -> dict[str, Any]:
    """Select a hypothesis for the given round.

    Args:
        round_num: Current round number (0-indexed).
        experiment_state: ExperimentState from InnerLoop (for future
            adaptive selection based on failure distribution, etc.).

    Returns:
        Hypothesis dict with name, description, and modifications.
    """
    if round_num in _HYPOTHESES:
        return dict(_HYPOTHESES[round_num])

    return _default_hypothesis(round_num)

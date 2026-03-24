"""SOPBench task loader — parse bank domain task JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_bank_tasks(path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Load bank tasks from SOPBench JSON.

    Returns:
        Dict mapping task_name → list of task variants.
        Each variant has: initial_database, constraints, constraint_parameters,
        directed_action_graph, user_instruction, user_prompt, user_goal, etc.
    """
    path = Path(path)
    with path.open() as f:
        raw = json.load(f)

    # Validate structure
    for name, variants in raw.items():
        if not isinstance(variants, list):
            raise ValueError(f"Task '{name}' must be a list of variants, got {type(variants).__name__}")
        for i, variant in enumerate(variants):
            if "directed_action_graph" not in variant:
                raise ValueError(f"Task '{name}' variant {i} missing directed_action_graph")

    return raw


def get_all_tool_names(tasks: dict[str, list[dict[str, Any]]]) -> set[str]:
    """Extract all unique tool names from tasks."""
    tools = set()
    for variants in tasks.values():
        for variant in variants:
            dag = variant.get("directed_action_graph", {})
            for node in dag.get("nodes", []):
                if isinstance(node, list) and len(node) >= 1:
                    tools.add(node[0])
    return tools


def flatten_tasks(tasks: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Flatten task dict into a list of (task_name, variant_index, variant) tuples."""
    flat = []
    for task_name, variants in tasks.items():
        for i, variant in enumerate(variants):
            flat.append({
                "task_name": task_name,
                "variant_index": i,
                **variant,
            })
    return flat

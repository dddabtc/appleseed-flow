"""SOPBench Task Loader — parse task JSON files from SOPBench.

Loads task definitions from SOPBench's JSON format and provides
structured access for the Bank SOP Compiler.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class SopBenchTaskLoader:
    """Load and iterate over SOPBench task definitions.

    Usage:
        loader = SopBenchTaskLoader("/path/to/SOPBench/data")
        tasks = loader.load_domain("bank")
        for task_name, instances in tasks.items():
            for i, instance in enumerate(instances):
                yaml_str = compiler.compile(instance, task_name=task_name)
    """

    def __init__(self, data_dir: str):
        self.data_dir = Path(data_dir)

    def load_domain(self, domain: str) -> dict[str, list[dict[str, Any]]]:
        """Load all tasks for a domain.

        Args:
            domain: Domain name (e.g., "bank", "dmv", "hotel").

        Returns:
            Dict mapping task_name → list of task instances.
        """
        path = self.data_dir / f"{domain}_tasks.json"
        if not path.exists():
            raise FileNotFoundError(f"Task file not found: {path}")

        with path.open() as f:
            return json.load(f)

    def list_domains(self) -> list[str]:
        """List available domain task files."""
        return sorted(
            p.stem.replace("_tasks", "")
            for p in self.data_dir.glob("*_tasks.json")
        )

    def get_task_instances(
        self,
        domain: str,
        task_name: str | None = None,
    ) -> list[tuple[str, dict[str, Any]]]:
        """Get task instances as (task_name, instance) tuples.

        Args:
            domain: Domain name.
            task_name: If provided, only return instances for this task.

        Returns:
            List of (task_name, task_instance_dict) tuples.
        """
        tasks = self.load_domain(domain)
        result = []
        for name, instances in tasks.items():
            if task_name and name != task_name:
                continue
            for instance in instances:
                result.append((name, instance))
        return result

    def get_tool_names(self, domain: str) -> set[str]:
        """Collect all unique tool names used in a domain's tasks."""
        tasks = self.load_domain(domain)
        tools: set[str] = set()

        for task_name, instances in tasks.items():
            tools.add(task_name)
            for instance in instances:
                dag = instance.get("directed_action_graph", {})
                for node in dag.get("nodes", []):
                    if isinstance(node, list) and len(node) >= 1 and isinstance(node[0], str):
                        tools.add(node[0])
                    elif isinstance(node, str) and not (node in {"or", "and", "single"} or node.startswith("not ")):
                        tools.add(node)

        return tools

    def get_sample_subset(
        self,
        domain: str,
        count: int = 5,
        seed: int = 42,
    ) -> list[tuple[str, int, dict[str, Any]]]:
        """Get a representative sample of tasks for smoke testing.

        Returns:
            List of (task_name, instance_index, task_instance) tuples.
        """
        import random
        rng = random.Random(seed)
        tasks = self.load_domain(domain)

        # Flatten and sample
        all_instances: list[tuple[str, int, dict[str, Any]]] = []
        for name, instances in tasks.items():
            for i, inst in enumerate(instances):
                all_instances.append((name, i, inst))

        return rng.sample(all_instances, min(count, len(all_instances)))

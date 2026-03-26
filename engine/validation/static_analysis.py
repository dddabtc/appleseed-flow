"""Static analysis for flows."""

from __future__ import annotations

from typing import Any

from engine.schema import validate_flow


def analyze_flow(flow_data: dict[str, Any]) -> dict[str, Any]:
    validated = validate_flow(flow_data)
    flow = validated['flow']
    steps = flow['steps']
    step_ids = [step['id'] for step in steps]
    reachable = _reachable_steps(steps)
    cycles = _detect_cycles(steps)
    unresolved_vars = _find_unresolved_vars(flow_data)
    return {
        'valid': True,
        'step_count': len(steps),
        'reachable_steps': sorted(reachable),
        'unreachable_steps': sorted(set(step_ids) - reachable),
        'cycles': cycles,
        'unresolved_variables': unresolved_vars,
    }


def _reachable_steps(steps: list[dict[str, Any]]) -> set[str]:
    if not steps:
        return set()
    index = {step['id']: step for step in steps}
    seen = set()
    stack = [steps[0]['id']]
    while stack:
        current = stack.pop()
        if current in seen or current not in index:
            continue
        seen.add(current)
        step = index[current]
        if step['type'] == 'branch':
            for cond in step.get('conditions', []):
                goto = cond.get('goto')
                if goto:
                    stack.append(goto)
        else:
            pos = steps.index(step)
            if pos + 1 < len(steps) and not step.get('terminal'):
                stack.append(steps[pos + 1]['id'])
    return seen


def _detect_cycles(steps: list[dict[str, Any]]) -> list[list[str]]:
    edges = {step['id']: [] for step in steps}
    for idx, step in enumerate(steps):
        if step['type'] == 'branch':
            edges[step['id']] = [cond['goto'] for cond in step.get('conditions', []) if cond.get('goto')]
        elif not step.get('terminal') and idx + 1 < len(steps):
            edges[step['id']] = [steps[idx + 1]['id']]
    cycles = []
    path = []
    visiting = set()
    visited = set()

    def dfs(node: str):
        if node in visiting:
            if node in path:
                cycles.append(path[path.index(node):] + [node])
            return
        if node in visited:
            return
        visiting.add(node)
        path.append(node)
        for nxt in edges.get(node, []):
            dfs(nxt)
        path.pop()
        visiting.remove(node)
        visited.add(node)

    for node in edges:
        dfs(node)
    return cycles


def _find_unresolved_vars(data: Any, found: list[str] | None = None) -> list[str]:
    if found is None:
        found = []
    if isinstance(data, str) and '{{' in data and '}}' in data:
        found.append(data)
    elif isinstance(data, dict):
        for value in data.values():
            _find_unresolved_vars(value, found)
    elif isinstance(data, list):
        for value in data:
            _find_unresolved_vars(value, found)
    return found

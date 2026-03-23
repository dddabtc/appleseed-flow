"""Dry-run validation using mocked execution."""

from __future__ import annotations

from typing import Any


def dry_run_flow(flow_data: dict[str, Any], inputs: dict[str, Any] | None = None) -> dict[str, Any]:
    flow = flow_data['flow']
    simulated = dict(inputs or {})
    visited = []
    for step in flow.get('steps', []):
        visited.append(step['id'])
        if step['type'] == 'branch':
            target = step.get('conditions', [{}])[0].get('goto')
            simulated['_branch_target'] = target
            break
        for key in step.get('output', {}):
            simulated[key] = f'mock_{key}'
        if step.get('terminal'):
            break
    return {'ok': True, 'visited_steps': visited, 'state': simulated}

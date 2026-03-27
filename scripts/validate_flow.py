#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml


SAFE_STEP_TYPES_BEFORE_AGENT = {
    "setup",
    "transform",
    "tool_call",
    "load",
    "prepare",
    "context",
    "inject_context",
}
SAFE_STEP_TYPES_AFTER_AGENT = {"gate", "noop", "branch", "tool_call"}
ARTIFACT_DIR_KEYS = {
    "scripts_dir",
    "code_dir",
    "logs_dir",
    "results_dir",
    "design_path",
    "plan_path",
    "thoughts_path",
    "report_path",
    "current_status_path",
    "artifact_root",
    "output_dir",
    "project_dir",
    "experiment_dir",
}
STD_ARTIFACT_NAMES = {
    "scripts/",
    "code/",
    "logs/",
    "results/",
    "design.md",
    "plan.md",
    "thoughts.md",
    "report.md",
    "current_status.md",
}
PYTHON_EVAL_PATTERNS = [
    re.compile(r"(^|[^A-Za-z0-9_])(eval|exec)\s*\(", re.IGNORECASE),
    re.compile(r"\bpython\b[^\n]*\b(eval|exec)\b", re.IGNORECASE),
]


class Reporter:
    def __init__(self) -> None:
        self.passes: list[str] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def ok(self, msg: str) -> None:
        self.passes.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def emit(self) -> int:
        for msg in self.passes:
            print(f"✅ PASS: {msg}")
        for msg in self.warnings:
            print(f"⚠️ WARN: {msg}")
        for msg in self.errors:
            print(f"❌ ERROR: {msg}")
        print()
        print(
            f"Summary: {len(self.passes)} passed, {len(self.warnings)} warnings, {len(self.errors)} errors"
        )
        return 1 if self.errors else 0


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError("top-level YAML must be a mapping")
    return data


def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return yaml.safe_dump(value, sort_keys=False)
    except Exception:
        return str(value)


def collect_nested_step_refs(node: Any) -> set[str]:
    refs: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"goto", "next", "on_success", "on_failure", "step", "step_id"} and isinstance(value, str):
                refs.add(value)
            elif key in {"steps", "depends_on", "requires"}:
                if isinstance(value, list):
                    refs.update(v for v in value if isinstance(v, str))
                elif isinstance(value, str):
                    refs.add(value)
            refs.update(collect_nested_step_refs(value))
    elif isinstance(node, list):
        for item in node:
            refs.update(collect_nested_step_refs(item))
    return refs


def get_flow(doc: dict[str, Any]) -> dict[str, Any]:
    if "flow" in doc and isinstance(doc["flow"], dict):
        return doc["flow"]
    return doc


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: validate_flow.py <flow.yaml>", file=sys.stderr)
        return 2

    path = Path(argv[1]).resolve()
    reporter = Reporter()

    if not path.is_file():
        print(f"Flow file not found: {path}", file=sys.stderr)
        return 2

    try:
        doc = load_yaml(path)
    except Exception as exc:
        print(f"YAML parse failed: {exc}", file=sys.stderr)
        return 2

    flow = get_flow(doc)
    if not isinstance(flow, dict):
        print("Invalid flow: missing 'flow' mapping", file=sys.stderr)
        return 2

    flow_id = flow.get("id") or path.stem
    flow_name = (flow.get("name") or flow.get("id") or path.stem or "").lower()
    steps = flow.get("steps")

    if not isinstance(steps, list) or not steps:
        reporter.error("flow must define a non-empty steps list")
        return reporter.emit()

    step_ids: list[str] = []
    step_map: dict[str, dict[str, Any]] = {}
    type_index: dict[str, list[int]] = {}
    refs: set[str] = set()
    agent_loop_steps: list[tuple[int, dict[str, Any]]] = []
    loop_steps: list[tuple[int, dict[str, Any]]] = []
    gate_steps: list[tuple[int, dict[str, Any]]] = []
    artifact_steps: list[tuple[int, dict[str, Any]]] = []

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            reporter.error(f"step #{idx + 1} must be a mapping")
            continue

        step_id = step.get("id")
        step_type = step.get("type")

        if not step_id:
            reporter.error(f"step #{idx + 1} is missing required field 'id'")
        elif not isinstance(step_id, str):
            reporter.error(f"step #{idx + 1} id must be a string")
        else:
            if step_id in step_map:
                reporter.error(f"duplicate step id '{step_id}'")
            else:
                step_ids.append(step_id)
                step_map[step_id] = step

        if not step_type:
            reporter.error(f"step '{step_id or idx + 1}' is missing required field 'type'")
        elif not isinstance(step_type, str):
            reporter.error(f"step '{step_id or idx + 1}' type must be a string")
        else:
            type_index.setdefault(step_type, []).append(idx)

        refs.update(collect_nested_step_refs(step))

        text = stringify(step)
        if any(pattern.search(text) for pattern in PYTHON_EVAL_PATTERNS):
            reporter.error(f"step '{step_id or idx + 1}' contains forbidden bare Python eval/exec usage")

        lowered = text.lower()
        if any(token in lowered for token in ["artifact", "experiment", "results/", "logs/", "report.md"]):
            artifact_steps.append((idx, step))

        if step_type == "agent_loop":
            agent_loop_steps.append((idx, step))
        if step_type == "loop":
            loop_steps.append((idx, step))
        if step_type in {"gate", "branch"}:
            gate_steps.append((idx, step))

    if not reporter.errors:
        reporter.ok("all steps define required id/type fields and step ids are unique")

    missing_refs = sorted(ref for ref in refs if ref not in step_map)
    if missing_refs:
        reporter.error("referenced step ids do not exist: " + ", ".join(missing_refs))
    else:
        reporter.ok("all referenced step ids resolve to declared steps")

    for _, step in loop_steps:
        step_id = step.get("id", "<unknown>")
        has_max = step.get("max_iterations") is not None
        body_text = stringify(step.get("body") or step.get("until") or step.get("exit_when") or step.get("conditions"))
        has_exit = any(token in body_text.lower() for token in ["until", "exit", "break", "stop", "done", "max_iterations"]) or any(
            key in step for key in ("until", "exit_when", "break_when", "conditions")
        )
        if has_max or has_exit:
            reporter.ok(f"loop step '{step_id}' has bounded iteration control")
        else:
            reporter.error(
                f"loop step '{step_id}' must declare max_iterations or another explicit exit condition"
            )

    for _, step in gate_steps:
        step_id = step.get("id", "<unknown>")
        conditions = step.get("conditions")
        input_data = step.get("input")
        has_condition_list = isinstance(conditions, list) and len(conditions) > 0
        has_else = has_condition_list and any(
            isinstance(item, dict) and (item.get("else") is True or "else" in item) for item in conditions
        )
        has_if = has_condition_list and any(isinstance(item, dict) and "if" in item for item in conditions)
        has_pass_fail = False
        body = stringify(step)
        if re.search(r"\bpass\b", body, re.IGNORECASE) and re.search(r"\bfail\b", body, re.IGNORECASE):
            has_pass_fail = True
        if has_condition_list and has_if:
            reporter.ok(f"gate/branch step '{step_id}' declares explicit conditions")
        elif input_data and has_pass_fail:
            reporter.ok(f"gate step '{step_id}' appears to define explicit pass/fail criteria")
        elif step.get("type") == "branch":
            reporter.error(f"branch step '{step_id}' must define at least one explicit 'if' condition")
        else:
            reporter.error(f"gate step '{step_id}' must define explicit pass/fail conditions")
        if step.get("type") == "branch" and not has_else:
            reporter.warn(f"branch step '{step_id}' has no explicit else/fallback path")

    if not gate_steps:
        reporter.warn("flow defines no gate/branch steps; audit/control checks may be missing")

    for idx, step in agent_loop_steps:
        step_id = step.get("id", "<unknown>")
        prev_step = steps[idx - 1] if idx > 0 and isinstance(steps[idx - 1], dict) else None
        next_step = steps[idx + 1] if idx + 1 < len(steps) and isinstance(steps[idx + 1], dict) else None

        prev_type = prev_step.get("type") if prev_step else None
        next_type = next_step.get("type") if next_step else None

        if prev_type in SAFE_STEP_TYPES_BEFORE_AGENT:
            reporter.ok(f"agent_loop step '{step_id}' has a setup/transform-like precursor")
        else:
            reporter.warn(
                f"agent_loop step '{step_id}' should be preceded by setup/transform context injection; found '{prev_type}'"
            )

        if next_type in SAFE_STEP_TYPES_AFTER_AGENT:
            reporter.ok(f"agent_loop step '{step_id}' has an audit/gate-like successor")
        else:
            reporter.warn(
                f"agent_loop step '{step_id}' should be followed by gate/noop-style audit; found '{next_type}'"
            )

        hooks = step.get("hooks") or step.get("hook") or {}
        if isinstance(hooks, dict):
            required = ["pre_llm", "post_llm", "pre_tool", "post_tool"]
            missing = [name for name in required if not hooks.get(name)]
            if missing:
                reporter.error(
                    f"agent_loop step '{step_id}' is missing required hook config entries: {', '.join(missing)}"
                )
            else:
                reporter.ok(f"agent_loop step '{step_id}' declares all required hook references")
        else:
            reporter.error(f"agent_loop step '{step_id}' must define hook configuration as a mapping")

    if not agent_loop_steps:
        reporter.ok("flow contains no agent_loop steps, so hook integrity checks are not applicable")

    if "autoresearch" in flow_name:
        phase_hits: dict[str, bool] = {"smoke": False, "poc": False, "full": False}
        flow_text = stringify(flow).lower()
        for phase in phase_hits:
            phase_hits[phase] = phase in flow_text
        missing_phases = [phase for phase, present in phase_hits.items() if not present]
        if missing_phases:
            reporter.error(
                "autoresearch flow must express telescope phases smoke → poc → full; missing: "
                + ", ".join(missing_phases)
            )
        else:
            reporter.ok("autoresearch flow contains telescope phases smoke → poc → full")

    if artifact_steps:
        artifact_text = stringify(flow).lower()
        present_names = [name for name in STD_ARTIFACT_NAMES if name.lower() in artifact_text]
        present_keys = [key for key in ARTIFACT_DIR_KEYS if key in artifact_text]
        if len(present_names) >= 4 or len(present_keys) >= 2:
            reporter.ok("flow appears to specify standard experiment artifact directory structure")
        else:
            reporter.warn(
                "flow appears to generate experiment artifacts but does not clearly specify the standard scripts/code/logs/results + design/plan/thoughts/report/current_status structure"
            )
    else:
        reporter.ok("no experiment artifact generation pattern detected; P5 directory check not applicable")

    return reporter.emit()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

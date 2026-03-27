#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path

DESIGN_PRINCIPLES = [f"P{i}." for i in range(8)]
HOOK_NAMES = ["pre_llm", "post_llm", "pre_tool", "post_tool"]
AUTORESEARCH_FLOW_GLOBS = [
    "**/autoresearch-loop.yaml",
    "**/autoresearch-loop.yml",
    "**/*autoresearch*.yaml",
    "**/*autoresearch*.yml",
]


def find_autoresearch_flow_candidates(repo_root: Path) -> list[Path]:
    seen: set[Path] = set()
    matches: list[Path] = []
    for pattern in AUTORESEARCH_FLOW_GLOBS:
        for path in repo_root.glob(pattern):
            if not path.is_file() or path in seen:
                continue
            seen.add(path)
            matches.append(path)
    return sorted(matches)


def check_yaml_flow_exists(repo_root: Path) -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    infos: list[str] = []
    candidates = find_autoresearch_flow_candidates(repo_root)
    if not candidates:
        warnings.append(
            "TODO: missing autoresearch flow YAML (expected autoresearch-loop.yaml or equivalent)"
        )
        return warnings, infos

    preferred = [p for p in candidates if p.name in {"autoresearch-loop.yaml", "autoresearch-loop.yml"}]
    chosen = preferred[0] if preferred else candidates[0]
    rel = chosen.relative_to(repo_root)
    infos.append(f"found autoresearch flow YAML: {rel}")
    return warnings, infos


def check_python_loop_bypass(repo_root: Path) -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    infos: list[str] = []
    path = repo_root / "engine" / "autoresearch" / "run_autoresearch.py"
    if not path.is_file():
        return warnings, ["run_autoresearch.py not found; skipping direct-loop check"]

    text = path.read_text(encoding="utf-8", errors="replace")
    has_inner_loop = bool(re.search(r"\bInnerLoop\b", text))
    has_run_round = bool(re.search(r"\.run_round\s*\(", text))
    if has_inner_loop and has_run_round:
        warnings.append(
            "autoresearch uses direct Python loop instead of YAML flow orchestration (violates P0)"
        )
    else:
        infos.append("run_autoresearch.py does not appear to bypass the flow engine with InnerLoop.run_round()")
    return warnings, infos


def check_design_doc(repo_root: Path) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []
    path = repo_root / "DESIGN_AUTORESEARCH_SOPBENCH.md"
    if not path.is_file():
        errors.append("missing DESIGN_AUTORESEARCH_SOPBENCH.md")
        return errors, warnings, infos

    text = path.read_text(encoding="utf-8", errors="replace")
    missing = [principle for principle in DESIGN_PRINCIPLES if principle not in text]
    if missing:
        errors.append(
            "DESIGN_AUTORESEARCH_SOPBENCH.md is missing principles: " + ", ".join(missing)
        )
    else:
        infos.append("design doc includes P0-P7 principles")
    return errors, warnings, infos


def check_hook_integrity(repo_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    infos: list[str] = []
    path = repo_root / "engine" / "steps" / "agent_loop.py"
    if not path.is_file():
        errors.append("missing engine/steps/agent_loop.py")
        return errors, infos

    text = path.read_text(encoding="utf-8", errors="replace")
    missing = [hook for hook in HOOK_NAMES if hook not in text]
    if missing:
        errors.append("agent_loop.py is missing required hook keywords: " + ", ".join(missing))
    else:
        infos.append("agent_loop.py contains pre_llm/post_llm/pre_tool/post_tool hook keywords")
    return errors, infos


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent

    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []

    yaml_warnings, yaml_infos = check_yaml_flow_exists(repo_root)
    warnings.extend(yaml_warnings)
    infos.extend(yaml_infos)

    bypass_warnings, bypass_infos = check_python_loop_bypass(repo_root)
    warnings.extend(bypass_warnings)
    infos.extend(bypass_infos)

    design_errors, design_warnings, design_infos = check_design_doc(repo_root)
    errors.extend(design_errors)
    warnings.extend(design_warnings)
    infos.extend(design_infos)

    hook_errors, hook_infos = check_hook_integrity(repo_root)
    errors.extend(hook_errors)
    infos.extend(hook_infos)

    for info in infos:
        print(f"INFO: {info}")
    for warning in warnings:
        print(f"WARN: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(
            f"FAIL: architecture compliance check found {len(errors)} error(s) and {len(warnings)} warning(s)"
        )
        return 1

    print(
        f"PASS: architecture compliance check found {len(errors)} error(s) and {len(warnings)} warning(s)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

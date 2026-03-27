#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

REQUIRED_DIRS = ["scripts", "code", "logs", "results"]
ROUND_WITH_OPTIONAL_DIRS = {"R0": {"scripts", "logs", "results"}}
REQUIRED_FILES = [
    "design.md",
    "plan.md",
    "thoughts.md",
    "report.md",
    "current_status.md",
]
REPORT_KEYWORDS = ["Verdict", "Reason", "Next"]
ROUND_WITH_OPTIONAL_RESULTS_JSON = {"R0", "R1"}


def find_round_dirs(experiments_dir: Path) -> list[Path]:
    round_dirs: list[Path] = []
    if not experiments_dir.exists():
        return round_dirs

    for benchmark_dir in sorted(p for p in experiments_dir.iterdir() if p.is_dir()):
        for round_dir in sorted(
            p
            for p in benchmark_dir.iterdir()
            if p.is_dir() and p.name.startswith("R") and p.name[1:].isdigit()
        ):
            round_dirs.append(round_dir)
    return round_dirs


def check_round(round_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    optional_dirs = ROUND_WITH_OPTIONAL_DIRS.get(round_dir.name, set())
    for dirname in REQUIRED_DIRS:
        path = round_dir / dirname
        if not path.is_dir() and dirname not in optional_dirs:
            errors.append(f"missing required directory: {dirname}/")

    for filename in REQUIRED_FILES:
        path = round_dir / filename
        if not path.is_file():
            errors.append(f"missing required file: {filename}")

    logs_dir = round_dir / "logs"
    if logs_dir.is_dir():
        plain_logs = sorted(p.relative_to(round_dir) for p in logs_dir.rglob("*.log"))
        if plain_logs:
            joined = ", ".join(str(p) for p in plain_logs)
            errors.append(f"logs contain uncompressed .log files: {joined}")

    results_dir = round_dir / "results"
    if results_dir.is_dir():
        json_files = sorted(results_dir.rglob("*.json"))
        if not json_files:
            if round_dir.name in ROUND_WITH_OPTIONAL_RESULTS_JSON:
                warnings.append(
                    "results/ has no .json artifacts; skipping failure because this is an early round"
                )
            else:
                errors.append("results/ must contain at least one .json file")

    report_path = round_dir / "report.md"
    if report_path.is_file():
        report_text = report_path.read_text(encoding="utf-8", errors="replace")
        missing_keywords = [keyword for keyword in REPORT_KEYWORDS if keyword not in report_text]
        if missing_keywords:
            errors.append(
                "report.md is missing required keywords: " + ", ".join(missing_keywords)
            )

    return errors, warnings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    experiments_dir = repo_root / "experiments"
    round_dirs = find_round_dirs(experiments_dir)

    if not round_dirs:
        print("WARN: no experiment round directories found under experiments/")
        return 0

    overall_errors = 0
    overall_warnings = 0

    for round_dir in round_dirs:
        errors, warnings = check_round(round_dir)
        overall_errors += len(errors)
        overall_warnings += len(warnings)

        status = "PASS" if not errors else "FAIL"
        rel = round_dir.relative_to(repo_root)
        print(f"[{status}] {rel}")
        for warning in warnings:
            print(f"  WARN: {warning}")
        for error in errors:
            print(f"  ERROR: {error}")

    print()
    if overall_errors:
        print(
            f"FAIL: {len(round_dirs)} round(s) checked, {overall_errors} error(s), {overall_warnings} warning(s)"
        )
        return 1

    print(
        f"PASS: {len(round_dirs)} round(s) checked, {overall_errors} error(s), {overall_warnings} warning(s)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

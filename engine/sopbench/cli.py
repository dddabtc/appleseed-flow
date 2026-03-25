"""CLI entry point for SOPBench bank task compilation and execution.

Usage:
    python -m engine.sopbench.cli compile --tasks data/bank_tasks.json --output-dir ./flows/
    python -m engine.sopbench.cli run --tasks data/bank_tasks.json --task-name apply_credit_card
    python -m engine.sopbench.cli run-all --tasks data/bank_tasks.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="engine.sopbench",
        description="SOPBench Bank Task Compiler & Runner",
    )
    sub = parser.add_subparsers(dest="command")

    # compile subcommand
    p_compile = sub.add_parser("compile", help="Compile tasks to YAML flows")
    p_compile.add_argument("--tasks", required=True, help="Path to bank_tasks.json")
    p_compile.add_argument("--output-dir", default="./compiled-flows", help="Output directory")
    p_compile.add_argument("--task-name", default=None, help="Compile single task by name")

    # run subcommand
    p_run = sub.add_parser("run", help="Run a single task")
    p_run.add_argument("--tasks", required=True, help="Path to bank_tasks.json")
    p_run.add_argument("--task-name", required=True, help="Task name to run")
    p_run.add_argument("--variant", type=int, default=0, help="Variant index")
    p_run.add_argument("--mock-llm", action="store_true", help="Use mock LLM adapter")
    p_run.add_argument("--llm-url", default=None, help="LLM API base URL (e.g. http://192.168.1.136:11434)")
    p_run.add_argument("--llm-model", default=None, help="LLM model name (e.g. ollama/qwen3.5:9b)")
    p_run.add_argument("--think", action=argparse.BooleanOptionalAction, default=False, help="Enable thinking mode")

    # run-all subcommand
    p_run_all = sub.add_parser("run-all", help="Run all tasks and report results")
    p_run_all.add_argument("--tasks", required=True, help="Path to bank_tasks.json")
    p_run_all.add_argument("--json", action="store_true", help="Output results as JSON")
    p_run_all.add_argument("--mock-llm", action="store_true", help="Use mock LLM adapter")
    p_run_all.add_argument("--llm-url", default=None, help="LLM API base URL")
    p_run_all.add_argument("--llm-model", default=None, help="LLM model name")
    p_run_all.add_argument("--think", action=argparse.BooleanOptionalAction, default=False, help="Enable thinking mode")

    args = parser.parse_args()

    if args.command == "compile":
        _compile(args)
    elif args.command == "run":
        _run_single(args)
    elif args.command == "run_all" or args.command == "run-all":
        _run_all(args)
    else:
        parser.print_help()
        sys.exit(1)


def _compile(args) -> None:
    from engine.sopbench import load_bank_tasks, compile_task_to_flow

    tasks = load_bank_tasks(args.tasks)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    import yaml

    targets = {args.task_name: tasks[args.task_name]} if args.task_name else tasks

    for task_name, variants in targets.items():
        for i, variant in enumerate(variants):
            flow_data = compile_task_to_flow(variant, task_name, i)
            out_path = output_dir / f"{task_name}-v{i}.yaml"
            with out_path.open("w") as f:
                yaml.dump(flow_data, f, default_flow_style=False, allow_unicode=True)
            print(f"  ✅ {out_path}")

    print(f"\nCompiled {sum(len(v) for v in targets.values())} flows to {output_dir}")


def _wire_llm(args) -> None:
    """Wire LLM adapter based on CLI args."""
    if getattr(args, "mock_llm", False):
        from engine.llm_mock import wire_mock_llm
        wire_mock_llm()
    else:
        from engine.llm_litellm import wire_litellm
        think = getattr(args, "think", False)
        wire_litellm(model=args.llm_model, api_base=args.llm_url, think=think)


def _run_single(args) -> None:
    from engine.sopbench import load_bank_tasks, compile_task_to_flow, register_bank_tools
    from engine.runner import FlowRunner

    tasks = load_bank_tasks(args.tasks)
    if args.task_name not in tasks:
        print(f"ERROR: Task '{args.task_name}' not found", file=sys.stderr)
        sys.exit(1)

    variants = tasks[args.task_name]
    if args.variant >= len(variants):
        print(f"ERROR: Variant {args.variant} not found (max: {len(variants)-1})", file=sys.stderr)
        sys.exit(1)

    variant = variants[args.variant]
    flow_data = compile_task_to_flow(variant, args.task_name, args.variant)

    register_bank_tools()
    _wire_llm(args)
    runner = FlowRunner(db_path=":memory:")
    state = runner.run(flow_data=flow_data, inputs={})

    print(f"Task: {args.task_name} v{args.variant}")
    print(f"Status: {state.status}")
    if state.error:
        print(f"Error: {state.error}")
    # Show key result fields
    skip_keys = {'initial_database', 'constraint_parameters', 'user_instruction', 'user_prompt', 'task_name', 'variant_index', 'action_should_succeed'}
    result = {k: v for k, v in state.data.items() if k not in skip_keys}
    if result:
        print(f"Result: {json.dumps(result, indent=2, default=str)}")
    runner.close()


def _run_all(args) -> None:
    from engine.sopbench import load_bank_tasks, compile_task_to_flow, register_bank_tools, flatten_tasks
    from engine.runner import FlowRunner

    tasks = load_bank_tasks(args.tasks)
    flat = flatten_tasks(tasks)
    register_bank_tools()
    _wire_llm(args)

    results = {"total": len(flat), "completed": 0, "failed": 0, "errors": [], "time_ms": 0}
    t0 = time.time()

    for task in flat:
        task_name = task["task_name"]
        variant = task["variant_index"]
        flow_data = compile_task_to_flow(task, task_name, variant)

        runner = FlowRunner(db_path=":memory:")
        try:
            state = runner.run(flow_data=flow_data, inputs={})
            if state.status == "completed":
                results["completed"] += 1
            else:
                results["failed"] += 1
                results["errors"].append(f"{task_name} v{variant}: {state.error}")
        except Exception as e:
            results["failed"] += 1
            results["errors"].append(f"{task_name} v{variant}: {e}")
        finally:
            runner.close()

    results["time_ms"] = int((time.time() - t0) * 1000)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(f"\nSOPBench Bank Results")
        print(f"  Total: {results['total']}")
        print(f"  Completed: {results['completed']}")
        print(f"  Failed: {results['failed']}")
        print(f"  Time: {results['time_ms']}ms")
        if results["errors"]:
            print(f"\nErrors:")
            for e in results["errors"][:10]:
                print(f"  ❌ {e}")


if __name__ == "__main__":
    main()

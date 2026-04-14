"""Appleseed Flow CLI entry point.

Usage:
    python -m engine <flow.yaml> [--input key=value ...] [--db path] [--model model] [--resume execution_id]

Examples:
    python -m engine examples/practical-autoresearch/autoresearch-loop.yaml \
        --input research_question="How to improve RAG?" \
        --input project_dir=/tmp/test-project \
        --input eval_command="python eval.py" \
        --input target_metric_threshold=0.05 \
        --input max_rounds=1
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any


def parse_input(args: list[str]) -> dict[str, Any]:
    """Parse --input key=value pairs, with type coercion."""
    inputs: dict[str, Any] = {}
    for arg in args:
        if "=" not in arg:
            print(f"ERROR: Invalid input format '{arg}', expected key=value", file=sys.stderr)
            sys.exit(1)
        key, value = arg.split("=", 1)
        # Type coercion
        if value.lower() == "true":
            inputs[key] = True
        elif value.lower() == "false":
            inputs[key] = False
        elif value.lower() in ("null", "none"):
            inputs[key] = None
        else:
            try:
                inputs[key] = int(value)
            except ValueError:
                try:
                    inputs[key] = float(value)
                except ValueError:
                    inputs[key] = value
    return inputs


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="engine",
        description="Appleseed Flow Engine — execute flow definitions",
    )
    parser.add_argument("flow", help="Path to the flow YAML file")
    parser.add_argument("--input", "-i", action="append", default=[], dest="inputs",
                        help="Input in key=value format (repeatable)")
    parser.add_argument("--db", default="appleseed_flow.db",
                        help="Path to SQLite state database (default: appleseed_flow.db)")
    parser.add_argument("--model", default=None,
                        help="LLM model for litellm (default: from LLM_MODEL env or gpt-4o-mini)")
    parser.add_argument("--resume", default=None,
                        help="Resume a paused/failed execution by ID")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Enable verbose logging")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate flow without executing")
    parser.add_argument("--json", action="store_true",
                        help="Output final state as JSON")
    parser.add_argument("--mock-llm", action="store_true",
                        help="Use mock LLM adapter (returns canned JSON for testing)")
    parser.add_argument("--llm-url", default=None,
                        help="LLM API base URL (e.g. http://192.168.1.136:11434 for Ollama)")
    parser.add_argument("--llm-model", default=None,
                        help="LLM model name (e.g. ollama/qwen3.5:9b). Overrides --model.")
    parser.add_argument("--think", action=argparse.BooleanOptionalAction, default=False,
                        help="Enable thinking/reasoning mode for Ollama models (default: off)")
    parser.add_argument("--no-budget", action="store_true",
                        help="Disable step/cost budget checks (for testing)")

    args = parser.parse_args()

    # Logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Validate flow file exists
    flow_path = Path(args.flow)
    if not flow_path.exists():
        print(f"ERROR: Flow file not found: {flow_path}", file=sys.stderr)
        sys.exit(1)

    # Parse inputs
    inputs = parse_input(args.inputs)

    # Dry run: just validate
    if args.dry_run:
        from engine.schema import load_flow_file
        try:
            data = load_flow_file(str(flow_path))
            flow = data["flow"]
            print(f"✅ Flow '{flow['id']}' v{flow['version']} is valid")
            print(f"   Steps: {len(flow['steps'])}")
            for s in flow["steps"]:
                print(f"   - {s['id']} ({s['type']})")
            sys.exit(0)
        except Exception as exc:
            print(f"❌ Validation failed: {exc}", file=sys.stderr)
            sys.exit(1)

    # Register built-in tools
    from engine.tools.bank import register_builtins
    register_builtins()

    # Wire LLM adapter
    if args.mock_llm:
        from engine.llm_mock import wire_mock_llm
        wire_mock_llm()
    else:
        from engine.llm_ollama import wire_ollama
        model = args.llm_model or args.model
        wire_ollama(model=model, api_base=args.llm_url, think=args.think)

    # Run
    from engine.runner import FlowRunner

    runner = FlowRunner(db_path=args.db)
    try:
        state = runner.run(
            flow_path=str(flow_path),
            inputs=inputs,
            execution_id=args.resume,
            _no_budget=args.no_budget,
        )

        if args.json:
            print(json.dumps(state.to_dict(), indent=2, default=str))
        else:
            print(f"\n{'='*60}")
            print(f"Execution: {state.execution_id}")
            print(f"Flow:      {state.flow_id}")
            print(f"Status:    {state.status}")
            print(f"Step:      {state.current_step_id}")
            if state.error:
                print(f"Error:     {state.error}")
            print(f"{'='*60}")

            # Print key outputs
            skip_keys = {"_loop_break", "loop_index"}
            print("\nOutputs:")
            for key, value in state.data.items():
                if key in skip_keys:
                    continue
                if isinstance(value, str) and len(value) > 200:
                    print(f"  {key}: [{len(value)} chars]")
                else:
                    print(f"  {key}: {value}")

        sys.exit(0 if state.status == "completed" else 1)
    finally:
        runner.close()


if __name__ == "__main__":
    main()

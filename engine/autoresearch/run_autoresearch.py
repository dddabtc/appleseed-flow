#!/usr/bin/env python3
"""YAML-driven autoresearch entry point for SOPBench evaluation."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Optional


from engine.autoresearch.evaluate_fn import make_evaluate_fn
from engine.autoresearch.flow_tools import AutoresearchRuntime, register_autoresearch_tools
from engine.autoresearch.llm_utils import LLMPricing
from engine.runner import FlowRunner
from engine.tools.bank import register_builtins

logger = logging.getLogger("atlas_flow.autoresearch.runner")


def _parse_max_cost_usd(value: str) -> Optional[float]:
    normalized = value.strip().lower()
    if normalized in {"none", "unlimited", "inf", "infinite"}:
        return None
    return float(value)


def main() -> None:
    # ── MCP Guard: block direct CLI invocation ─────────────────────
    # The experiment-mcp server sets EXPERIMENT_MCP_SESSION automatically.
    # Direct CLI calls are blocked to enforce the experiment lifecycle.
    # Human override: EXPERIMENT_MCP_SESSION=manual python3 -m engine.autoresearch.run_autoresearch ...
    if not os.environ.get("EXPERIMENT_MCP_SESSION"):
        print("ERROR: Direct CLI invocation blocked.", file=sys.stderr)
        print("Use the experiment MCP server: setup_experiment → run_experiment → finalize_experiment", file=sys.stderr)
        print("To bypass (human override only): set EXPERIMENT_MCP_SESSION=manual", file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Run SOPBench autoresearch evaluation")
    parser.add_argument("--baseline", type=float, required=True,
                        help="Baseline pass rate from prior SOPBench run "
                             "(react=0.6716, fc=0.5970)")
    parser.add_argument("--mode", default="fc", choices=["react", "fc"],
                        help="Evaluation mode: react or fc (default: fc)")
    parser.add_argument("--model", default="qwen3.5:9b", help="Model name")
    parser.add_argument("--api-base", default="http://192.168.1.136:11434", help="LLM API base URL")
    parser.add_argument("--api-key", default="", help="API key for OpenAI-compatible endpoints")
    parser.add_argument("--fallback-api-base", default="", help="Fallback OpenAI-compatible API base URL")
    parser.add_argument("--fallback-api-key", default="", help="Fallback API key for OpenAI-compatible endpoint")
    parser.add_argument("--tasks-path", default="data/bank_tasks.json", help="Bank tasks JSON path")
    parser.add_argument("--task-ids", default="", help="Comma-separated task_name filters (e.g. open_account,deposit_funds)")
    parser.add_argument("--benchmark-name", default=None,
                        help="Benchmark name for artifacts (default: sopbench-<tasks stem>)")
    parser.add_argument("--max-rounds", type=int, default=20, help="Maximum autoresearch rounds")
    parser.add_argument("--threshold", type=float, default=0.05, help="Target improvement threshold")
    parser.add_argument("--max-steps", type=int, default=18, help="Max agent loop steps")
    parser.add_argument("--smoke-size", type=int, default=5, help="Tasks to run in smoke phase")
    parser.add_argument("--poc-size", type=int, default=20, help="Tasks to run in poc phase")
    parser.add_argument("--full-size", type=int, default=None,
                        help="Tasks to run in full phase (default: all tasks)")
    parser.add_argument("--stop-after-phase", default=None, choices=["smoke", "poc"],
                        help="Stop a round after the given phase instead of continuing to later phases")
    parser.add_argument("--regression-threshold", type=float, default=0.05,
                        help="Reject if regression exceeds this absolute delta")
    parser.add_argument("--max-cost-usd", type=_parse_max_cost_usd, default=None,
                        help="Maximum total autoresearch LLM budget in USD (default: unlimited; also accepts none/unlimited)")
    parser.add_argument("--input-cost-per-m", type=float, default=15.0,
                        help="Estimated USD cost per 1M prompt tokens")
    parser.add_argument("--output-cost-per-m", type=float, default=75.0,
                        help="Estimated USD cost per 1M completion tokens")
    parser.add_argument("--project-dir", default=".", help="Project directory (for ledger)")
    parser.add_argument("--ledger", default=None, help="Ledger path (default: project_dir/ledger.jsonl)")
    parser.add_argument("--think", action="store_true", help="Enable Ollama think mode")
    parser.add_argument("--fresh", action="store_true", help="Ignore existing ledger, start fresh")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    project_dir = Path(args.project_dir).resolve()
    repo_root = Path(__file__).resolve().parents[2]
    ledger_path = Path(args.ledger) if args.ledger else project_dir / "ledger.jsonl"

    benchmark_name = args.benchmark_name
    if not benchmark_name:
        tasks_stem = Path(args.tasks_path).stem.removesuffix("_tasks")
        benchmark_name = f"sopbench-{tasks_stem}"

    llm_url = args.api_base
    api_key = args.api_key
    llm_model = args.model if api_key else f"ollama/{args.model}"
    llm_auth_env = "OPENAI_API_KEY" if api_key else ""
    fallback_llm_auth_env = "OPENAI_API_KEY_FALLBACK" if args.fallback_api_base else ""
    pricing = LLMPricing(
        input_per_m_tokens=args.input_cost_per_m,
        output_per_m_tokens=args.output_cost_per_m,
    )

    if api_key:
        from engine.llm_openai_compat import wire_openai_compat
        wire_openai_compat(
            model=llm_model,
            api_base=llm_url,
            api_key=api_key,
            timeout=300,
            fallback_api_base=args.fallback_api_base,
            fallback_api_key=args.fallback_api_key,
        )
        if args.fallback_api_base:
            print(f"🔗 LLM: OpenAI-compat {llm_model} @ {llm_url} (fallback: {args.fallback_api_base})")
        else:
            print(f"🔗 LLM: OpenAI-compat {llm_model} @ {llm_url}")
    else:
        from engine.llm_ollama import wire_ollama
        wire_ollama(model=llm_model, api_base=llm_url, think=args.think)
        print(f"🔗 LLM: Ollama {llm_model} @ {llm_url}")

    task_ids = [t.strip() for t in args.task_ids.split(",") if t.strip()]

    eval_fn = make_evaluate_fn(
        llm_url=args.api_base,
        llm_model=llm_model,
        tasks_path=str(Path(args.tasks_path).resolve() if Path(args.tasks_path).is_absolute() else (repo_root / args.tasks_path).resolve()),
        project_dir=str(project_dir),
        think=args.think,
        compile_mode="agent_loop",
        agent_max_steps=args.max_steps,
        agent_max_tool_calls=10,
        pricing=pricing,
        api_key=api_key,
        fallback_llm_url=args.fallback_api_base,
        fallback_api_key=args.fallback_api_key,
        task_ids=task_ids,
    )

    runtime = AutoresearchRuntime(
        baseline_score=args.baseline,
        target_threshold=args.threshold,
        max_rounds=args.max_rounds,
        project_dir=project_dir,
        ledger_path=ledger_path,
        llm_url=llm_url,
        llm_model=llm_model,
        llm_auth_env=llm_auth_env,
        fallback_llm_url=args.fallback_api_base,
        fallback_llm_auth_env=fallback_llm_auth_env,
        think=args.think,
        max_cost_usd=args.max_cost_usd,
        pricing=pricing,
        regression_reject_threshold=args.regression_threshold,
        benchmark_name=benchmark_name,
        phase_sizes={"smoke": args.smoke_size, "poc": args.poc_size, "full": args.full_size},
        stop_after_phase=args.stop_after_phase,
        evaluate_fn=eval_fn,
    )
    eval_fn.progress_callback = runtime.report_progress

    register_builtins()
    register_autoresearch_tools(runtime)

    flow_path = repo_root / "flows" / "autoresearch-loop.yaml"
    if not flow_path.exists():
        raise FileNotFoundError(f"Autoresearch flow not found: {flow_path}")

    inputs = {
        "baseline": args.baseline,
        "max_rounds": args.max_rounds,
        "smoke_size": args.smoke_size,
        "poc_size": args.poc_size,
        "full_size": args.full_size,
        "stop_after_phase": args.stop_after_phase,
        "fresh": args.fresh,
    }

    print(
        f"\n🔬 Autoresearch: mode={args.mode} model={args.model} baseline={args.baseline:.4f} "
        f"max_rounds={args.max_rounds} threshold={args.threshold} max_steps={args.max_steps}"
    )
    print(
        f"   Phase sizes: smoke={args.smoke_size} poc={args.poc_size} "
        f"full={args.full_size if args.full_size is not None else 'all'} "
        f" stop_after_phase={args.stop_after_phase or 'none'}"
    )
    budget_label = "unlimited" if args.max_cost_usd is None else f"${args.max_cost_usd:.2f}"
    print(f"   Budget: {budget_label}  Ledger: {ledger_path}")
    print(f"   Flow: {flow_path}\n")

    runner = FlowRunner(db_path=":memory:")
    try:
        state = runner.run(flow_path=str(flow_path), inputs=inputs)
    finally:
        runner.close()

    summary = state.data.get("summary", runtime.summary())
    print("=" * 60)
    print("📊 Autoresearch Summary")
    print(f"   Baseline:  {summary['baseline_score']:.4f}")
    print(f"   Current:   {summary['current_score']:.4f}")
    print(f"   Delta:     {summary['improvement']:+.4f}")
    print(f"   Rounds:    {summary['total_rounds']}")
    print(f"   Accepts:   {summary['accepts']}  Rejects: {summary['rejects']}  Explores: {summary['explores']}")
    print(f"   Cost:      ${summary['total_cost_usd']:.4f}")
    print(f"   Elapsed:   {summary['elapsed_total']:.1f}s")
    print("=" * 60)
    print(f"📄 Summary written to {state.data.get('summary_path', project_dir / 'autoresearch_summary.json')}")
    print(f"📄 Report written to {state.data.get('report_path', project_dir / 'autoresearch_report.md')}")

    if state.status != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

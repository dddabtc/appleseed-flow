#!/usr/bin/env python3
"""Autoresearch entry point for SOPBench evaluation.

This Python runner is the supported execution path. The YAML files under
`examples/practical-autoresearch/` are design references only; they are not
loaded at runtime. This module mirrors that design with explicit Python steps:
hypothesis selection, telescope phases, deep analysis, acceptance gates,
round logging, and SOTA scanning.

Usage:
    # Full run with baseline from prior fc run
    python -m engine.autoresearch.run_autoresearch --baseline 0.42

    # Override model / rounds / threshold
    python -m engine.autoresearch.run_autoresearch \
        --baseline 0.42 \
        --model qwen3.5:9b \
        --api-base http://192.168.1.136:11434 \
        --max-rounds 10 \
        --threshold 0.05

    # Via wrapper script
    ./run_autoresearch.sh --baseline 0.42 [--max-rounds 5]
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from engine.autoresearch.evaluate_fn import make_evaluate_fn
from engine.autoresearch.hypothesis_selector import select_hypothesis
from engine.autoresearch.inner_loop import InnerLoop, RoundResult
from engine.autoresearch.acceptance_gates import GateDecision
from engine.autoresearch.llm_utils import LLMPricing

logger = logging.getLogger("atlas_flow.autoresearch.runner")


# ── Ledger helpers ────────────────────────────────────────────────────


def _load_ledger(path: Path) -> list[dict]:
    """Load existing ledger entries from JSONL."""
    entries: list[dict] = []
    if not path.exists():
        return entries
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    logger.warning("Skipping malformed ledger line: %s", line[:80])
    return entries


def _resume_state(ledger_entries: list[dict], loop: InnerLoop) -> int:
    """Replay ledger entries into InnerLoop state for resume.

    Returns the next round number to run.
    """
    if not ledger_entries:
        return 0

    for entry in ledger_entries:
        rr = RoundResult(
            round_num=entry["round"],
            smoke_score=entry.get("smoke_score", entry.get("coarse_score")),
            poc_score=entry.get("poc_score", entry.get("fine_score")),
            full_score=entry.get("full_score"),
            elapsed_seconds=entry.get("elapsed_seconds", 0.0),
            failure_distribution=entry.get("failure_distribution", {}),
            cost_usd=entry.get("cost_usd", 0.0),
            llm_usage=entry.get("llm_usage", {}),
            details={
                "hypothesis": entry.get("hypothesis", {}),
                "phase_scores": entry.get("phase_scores", {}),
                "phase_analyses": entry.get("phase_analyses", {}),
                "telescope_summary": entry.get("telescope_summary", {}),
                "deep_analysis": entry.get("deep_analysis", {}),
                "sota_scan": entry.get("sota_scan", {}),
                "budget_exceeded": entry.get("budget_exceeded", False),
            },
        )
        if entry.get("verdict") and entry["verdict"] != "N/A":
            rr.gate_decision = GateDecision(
                verdict=entry["verdict"],
                confidence=entry.get("confidence", "medium"),
                reason=entry.get("reason", ""),
                details={},
            )

        loop.state.rounds.append(rr)
        loop.state.total_cost_usd += rr.cost_usd

        # Update counters
        v = entry.get("verdict", "")
        if v == "ACCEPT":
            loop.state.accept_count += 1
            accepted_score = entry.get("full_score")
            if accepted_score is None:
                accepted_score = entry.get("poc_score", entry.get("fine_score"))
            if accepted_score is None:
                accepted_score = entry.get("smoke_score", entry.get("coarse_score"))
            if accepted_score is not None:
                loop.state.current_score = accepted_score
        elif v == "REJECT":
            loop.state.reject_count += 1
        elif v == "EXPLORE":
            loop.state.explore_count += 1

    last_round = max(e["round"] for e in ledger_entries)
    next_round = last_round + 1

    return next_round


# ── Main ──────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SOPBench autoresearch evaluation")
    parser.add_argument("--baseline", type=float, required=True,
                        help="Baseline pass rate from prior SOPBench run "
                             "(react=0.6716, fc=0.5970)")
    parser.add_argument("--mode", default="fc", choices=["react", "fc"],
                        help="Evaluation mode: react or fc (default: fc)")
    parser.add_argument("--model", default="qwen3.5:9b", help="Model name")
    parser.add_argument("--api-base", default="http://192.168.1.136:11434", help="LLM API base URL")
    parser.add_argument("--api-key", default="", help="API key for OpenAI-compatible endpoints")
    parser.add_argument("--tasks-path", default="data/bank_tasks.json", help="Bank tasks JSON path")
    parser.add_argument("--benchmark-name", default=None,
                        help="Benchmark name for artifacts (default: sopbench-<tasks stem>)")
    parser.add_argument("--max-rounds", type=int, default=20, help="Maximum autoresearch rounds")
    parser.add_argument("--threshold", type=float, default=0.05, help="Target improvement threshold")
    parser.add_argument("--max-steps", type=int, default=10, help="Max agent loop steps")
    parser.add_argument("--smoke-size", type=int, default=5, help="Tasks to run in smoke phase")
    parser.add_argument("--poc-size", type=int, default=20, help="Tasks to run in poc phase")
    parser.add_argument("--full-size", type=int, default=None,
                        help="Tasks to run in full phase (default: all tasks)")
    parser.add_argument("--stop-after-phase", default=None, choices=["smoke", "poc"],
                        help="Stop a round after the given phase instead of continuing to later phases")
    parser.add_argument("--regression-threshold", type=float, default=0.05,
                        help="Reject if regression exceeds this absolute delta")
    parser.add_argument("--max-cost-usd", type=float, default=50.0,
                        help="Maximum total autoresearch LLM budget in USD")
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
    ledger_path = Path(args.ledger) if args.ledger else project_dir / "ledger.jsonl"

    benchmark_name = args.benchmark_name
    if not benchmark_name:
        tasks_stem = Path(args.tasks_path).stem.removesuffix("_tasks")
        benchmark_name = f"sopbench-{tasks_stem}"

    # Shared LLM config
    llm_url = args.api_base
    api_key = args.api_key
    # If api_key is set, treat model name as-is (OpenAI-compat); otherwise prefix with ollama/
    llm_model = args.model if api_key else f"ollama/{args.model}"
    pricing = LLMPricing(
        input_per_m_tokens=args.input_cost_per_m,
        output_per_m_tokens=args.output_cost_per_m,
    )

    # ── Load existing ledger ──────────────────────────────────────────
    ledger_entries = _load_ledger(ledger_path) if not args.fresh else []
    if ledger_entries and not args.fresh:
        print(f"📄 Found existing ledger with {len(ledger_entries)} round(s)")
    elif args.fresh and ledger_path.exists():
        print("🔄 --fresh: ignoring existing ledger")

    # ── Create InnerLoop ──────────────────────────────────────────────
    # baseline_score from prior direct SOPBench run (react/fc)
    loop = InnerLoop(
        baseline_score=args.baseline,
        target_threshold=args.threshold,
        max_rounds=args.max_rounds,
        project_dir=str(project_dir),
        ledger_path=str(ledger_path),
        llm_url=llm_url,
        llm_model=llm_model,
        think=args.think,
        max_cost_usd=args.max_cost_usd,
        pricing=pricing,
        regression_reject_threshold=args.regression_threshold,
        benchmark_name=benchmark_name,
        phase_sizes={
            "smoke": args.smoke_size,
            "poc": args.poc_size,
            "full": args.full_size,
        },
        stop_after_phase=args.stop_after_phase,
    )

    # ── Resume from ledger ────────────────────────────────────────────
    start_round = _resume_state(ledger_entries, loop)
    if start_round > 0:
        print(f"⏩ Resuming from round {start_round}")
    # Restore baseline from CLI arg (don't let resume override it)
    loop.state.baseline_score = args.baseline

    # ── Wire global LLM adapter ─────────────────────────────────────
    # This must happen before hypothesis selection or deep analysis
    if api_key:
        from engine.llm_openai_compat import wire_openai_compat
        wire_openai_compat(model=llm_model, api_base=llm_url, api_key=api_key, timeout=300)
        print(f"🔗 LLM: OpenAI-compat {llm_model} @ {llm_url}")
    else:
        from engine.llm_ollama import wire_ollama
        wire_ollama(model=llm_model, api_base=llm_url, think=args.think)
        print(f"🔗 LLM: Ollama {llm_model} @ {llm_url}")

    # ── Create evaluate_fn ────────────────────────────────────────────
    eval_fn = make_evaluate_fn(
        llm_url=args.api_base,
        llm_model=llm_model,
        tasks_path=str(project_dir / args.tasks_path),
        project_dir=str(project_dir),
        think=args.think,
        compile_mode="agent_loop",
        agent_max_steps=args.max_steps,
        pricing=pricing,
        api_key=api_key,
    )

    # ── Autoresearch loop ─────────────────────────────────────────────
    print(f"\n🔬 Autoresearch: mode={args.mode} model={args.model} baseline={args.baseline:.4f} "
          f"max_rounds={args.max_rounds} threshold={args.threshold} max_steps={args.max_steps}")
    print(f"   Phase sizes: smoke={args.smoke_size} poc={args.poc_size} full={args.full_size if args.full_size is not None else 'all'}"
          f"  stop_after_phase={args.stop_after_phase or 'none'}")
    print(f"   Budget: ${args.max_cost_usd:.2f}  Ledger: {ledger_path}\n")

    for round_num in range(start_round, args.max_rounds):
        # Select hypothesis (LLM-guided)
        hypothesis = select_hypothesis(
            round_num,
            loop.state,
            llm_url=llm_url,
            llm_model=llm_model,
            think=args.think,
            pricing=pricing,
        )
        print(f"═══ Round {round_num}: {hypothesis['name']} ═══")
        print(f"    {hypothesis['description']}")
        print(f"    Baseline: {loop.state.baseline_score:.4f}")
        if hypothesis.get("rationale"):
            print(f"    Why: {hypothesis['rationale']}")

        # Run round (smoke → poc → full)
        result = loop.run_round(
            round_num=round_num,
            evaluate_fn=eval_fn,
            hypothesis=hypothesis,
        )

        # Print results
        verdict = result.gate_decision.verdict if result.gate_decision else "?"
        emoji = {"ACCEPT": "✅", "REJECT": "❌", "EXPLORE": "🔍"}.get(verdict, "❓")
        print(f"    Smoke: {result.smoke_score}  POC: {result.poc_score}  "
              f"Full: {result.full_score}")
        print(f"    {emoji} {verdict}: {result.gate_decision.reason if result.gate_decision else 'N/A'}")
        print(f"    Cost: ${result.cost_usd:.4f} (total ${loop.state.total_cost_usd:.4f})")
        print(f"    Elapsed: {result.elapsed_seconds:.1f}s")

        if result.failure_distribution:
            non_zero = {k: v for k, v in result.failure_distribution.items() if v > 0}
            if non_zero:
                print(f"    Failures: {non_zero}")
                top_failure = max(result.failure_distribution, key=result.failure_distribution.get)
                print(f"    📊 Top failure: {top_failure} ({result.failure_distribution[top_failure]})")

        # Deep analysis summary
        deep = result.details.get("deep_analysis", {})
        if deep.get("evidence_summary"):
            print(f"    Analysis: {deep['evidence_summary']}")
        sota = result.details.get("sota_scan", {})
        if sota.get("scan_summary"):
            print(f"    SOTA: {sota['scan_summary']}")

        print()

        # Check stop condition
        should_stop, reason = loop.should_stop()
        if should_stop:
            print(f"🛑 Stopping: {reason}")
            break

    # ── Summary ───────────────────────────────────────────────────────
    summary = loop.summary()
    print("=" * 60)
    print("📊 Autoresearch Summary")
    print(f"   Baseline:  {summary['baseline_score']:.4f}")
    print(f"   Current:   {summary['current_score']:.4f}")
    print(f"   Delta:     {summary['improvement']:+.4f}")
    print(f"   Rounds:    {summary['total_rounds']}")
    print(f"   Accepts:   {summary['accepts']}  Rejects: {summary['rejects']}  "
          f"Explores: {summary['explores']}")
    print(f"   Cost:      ${summary['total_cost_usd']:.4f}")
    print(f"   Elapsed:   {summary['elapsed_total']:.1f}s")
    print("=" * 60)

    # Write summary to file
    summary_path = project_dir / "autoresearch_summary.json"
    with summary_path.open("w") as f:
        json.dump(summary, f, indent=2)
    print(f"📄 Summary written to {summary_path}")

    # ── Final Report ──────────────────────────────────────────────────
    report_lines = [
        "# Autoresearch Final Report\n",
        f"**Model:** {args.model}  ",
        f"**Baseline:** {summary['baseline_score']:.4f}  ",
        f"**Current:** {summary['current_score']:.4f}  ",
        f"**Delta:** {summary['improvement']:+.4f}  ",
        f"**Rounds:** {summary['total_rounds']}  ",
        f"**Cost:** ${summary['total_cost_usd']:.4f}  ",
        f"**Elapsed:** {summary['elapsed_total']:.1f}s\n",
        "## Round-by-Round Progression\n",
        "| Round | Hypothesis | Smoke | POC | Full | Verdict |",
        "|-------|-----------|-------|-----|------|---------|",
    ]

    best_score = summary['baseline_score']
    best_hypothesis = "baseline"
    for rr in loop.state.rounds:
        v = rr.gate_decision.verdict if rr.gate_decision else "?"
        hyp_name = (rr.details.get("hypothesis") or {}).get("name", "")
        candidate_best = rr.full_score if rr.full_score is not None else rr.poc_score if rr.poc_score is not None else rr.smoke_score
        if candidate_best is not None and candidate_best > best_score:
            best_score = candidate_best
            best_hypothesis = hyp_name or f"round_{rr.round_num}"
        report_lines.append(
            f"| {rr.round_num} | {hyp_name} | "
            f"{rr.smoke_score if rr.smoke_score is not None else '-'} | "
            f"{rr.poc_score if rr.poc_score is not None else '-'} | "
            f"{rr.full_score if rr.full_score is not None else '-'} | {v} |"
        )

    report_lines.extend([
        f"\n## Best Result\n",
        f"- **Score:** {best_score:.4f}",
        f"- **Source:** {best_hypothesis}\n",
        "## Recommendation\n",
    ])
    if summary['improvement'] > args.threshold:
        report_lines.append("✅ **ACCEPT** — Significant improvement found. Recommend adopting the best hypothesis.")
    elif summary['improvement'] > 0:
        report_lines.append("🔍 **EXPLORE** — Marginal improvement. Consider more rounds or refined hypotheses.")
    else:
        report_lines.append("❌ **NO IMPROVEMENT** — No hypothesis beat the baseline. Review failure distributions.")

    report_lines.append("")

    report_path = project_dir / "autoresearch_report.md"
    with report_path.open("w") as f:
        f.write("\n".join(report_lines))
    print(f"📄 Report written to {report_path}")


if __name__ == "__main__":
    main()

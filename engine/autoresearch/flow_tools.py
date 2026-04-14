"""Runtime tool handlers for YAML-driven autoresearch flows."""

from __future__ import annotations

import copy
import json
import logging
import os
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.autoresearch.acceptance_gates import GateDecision, acceptance_gate, check_stop_condition
from engine.autoresearch.experiment_artifacts import finalize_experiment_dir, init_experiment_dir
from engine.autoresearch.hypothesis_selector import select_hypothesis
from engine.autoresearch.inner_loop import ExperimentState, RoundResult
from engine.autoresearch.llm_utils import LLMPricing, call_json, snapshot_usage, usage_delta
from engine.notifications import send_stdout_notification, send_telegram_notification, send_webhook_notification
from engine.tools.registry import ToolDefinition, register_tool

logger = logging.getLogger("appleseed_flow.autoresearch.flow_tools")


@dataclass
class AutoresearchRuntime:
    baseline_score: float
    target_threshold: float
    max_rounds: int
    project_dir: Path
    ledger_path: Path
    llm_url: str | None
    llm_model: str | None
    think: bool
    max_cost_usd: float | None
    pricing: LLMPricing
    regression_reject_threshold: float
    benchmark_name: str
    phase_sizes: dict[str, int | None]
    stop_after_phase: str | None
    evaluate_fn: Any
    llm_auth_env: str = ""
    fallback_llm_url: str | None = ""
    fallback_llm_auth_env: str = ""
    state: ExperimentState = field(init=False)
    active_round_result: RoundResult | None = field(default=None, init=False)
    active_hypothesis: dict[str, Any] | None = field(default=None, init=False)
    active_round_started_at: float | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.state = ExperimentState(
            baseline_score=self.baseline_score,
            current_score=self.baseline_score,
        )

    def _notification_config(self) -> dict[str, Any] | None:
        channel = os.getenv("AUTORESEARCH_NOTIFICATION_CHANNEL")
        if not channel:
            return None
        config: dict[str, Any] = {"channel": channel, "message": ""}
        if channel == "telegram":
            bot_token = os.getenv("AUTORESEARCH_TELEGRAM_BOT_TOKEN")
            chat_id = os.getenv("AUTORESEARCH_TELEGRAM_CHAT_ID")
            if not bot_token or not chat_id:
                logger.warning("Telegram notification channel configured but bot token/chat id missing")
                return None
            config.update({"bot_token": bot_token, "chat_id": chat_id})
        elif channel == "webhook":
            url = os.getenv("AUTORESEARCH_WEBHOOK_URL")
            if not url:
                logger.warning("Webhook notification channel configured but AUTORESEARCH_WEBHOOK_URL missing")
                return None
            config.update({"url": url})
        elif channel != "stdout":
            logger.warning("Unknown notification channel: %s", channel)
            return None
        return config

    def _send_notification(self, message: str, **extra: Any) -> dict[str, Any] | None:
        config = self._notification_config()
        if not config:
            return None
        payload = {**config, **extra, "message": message}
        try:
            if config["channel"] == "telegram":
                return send_telegram_notification(payload)
            if config["channel"] == "webhook":
                payload.setdefault("body", {k: v for k, v in extra.items() if k != "message"} | {"message": message})
                return send_webhook_notification(payload)
            return send_stdout_notification(payload)
        except Exception as exc:
            logger.warning("Failed to send autoresearch notification: %s", exc)
            return None

    def report_progress(self, payload: dict[str, Any]) -> None:
        event = payload.get("event")
        phase = str(payload.get("phase", "unknown")).upper()
        if event == "batch_progress":
            completed = int(payload.get("completed", 0))
            total = int(payload.get("total", 0))
            pct = (completed / total * 100.0) if total else 0.0
            passed = int(payload.get("passed", 0))
            failed = int(payload.get("failed", 0))
            score = float(payload.get("score_so_far", 0.0))
            trigger = str(payload.get("trigger", "interval"))
            elapsed_seconds = float(payload.get("elapsed_seconds", 0.0))

            if trigger == "milestone":
                message = (
                    f"[MILESTONE] {phase} {completed}/{total} ({pct:.0f}%)\n"
                    f"score={score:.3f} pass={passed} fail={failed}\n"
                    f"elapsed={elapsed_seconds/60:.1f}m trigger=milestone"
                )
            else:
                message = (
                    f"[STATS] {phase} {completed}/{total} ({pct:.0f}%) | "
                    f"score={score:.3f} | pass={passed} fail={failed} | "
                    f"elapsed={elapsed_seconds/60:.1f}m"
                )
            message = message[:800]
            logger.info(message)
            self._send_notification(
                message,
                event="batch_progress",
                phase=payload.get("phase"),
                completed=completed,
                total=total,
                passed=passed,
                failed=failed,
                score_so_far=score,
                elapsed_seconds=elapsed_seconds,
                trigger=trigger,
                notification_tier="tier1" if trigger == "milestone" else "tier2",
            )
            return
        if event == "batch_complete":
            completed = int(payload.get("completed", 0))
            total = int(payload.get("total", 0))
            passed = int(payload.get("passed", 0))
            failed = int(payload.get("failed", 0))
            score = float(payload.get("score", 0.0))
            completion_rate = float(payload.get("completion_rate", 0.0))
            message = (
                f"[SUMMARY] {phase} complete — score: {score:.3f} ({passed}/{total}), "
                f"pass/fail: {passed}/{failed}, completion: {completion_rate:.3f}"
            )[:800]
            logger.info(message)
            self._send_notification(
                message,
                event="batch_complete",
                phase=payload.get("phase"),
                completed=completed,
                total=total,
                passed=passed,
                failed=failed,
                score=score,
                completion_rate=completion_rate,
                elapsed_seconds=float(payload.get("elapsed_seconds", 0.0)),
                error_breakdown=payload.get("error_breakdown", {}),
                notification_tier="summary",
            )

    def projected_gate_verdict(self, score: float | None) -> str:
        if score is None:
            return "REJECT"
        if score > self.state.baseline_score + self.target_threshold:
            return "ACCEPT"
        if score >= self.state.baseline_score - self.regression_reject_threshold:
            return "EXPLORE"
        return "REJECT"

    def empty_usage(self) -> dict[str, Any]:
        return {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0.0,
        }

    def add_usage(self, round_result: RoundResult, usage: dict[str, Any] | None) -> None:
        if not usage:
            return
        for key in ("calls", "prompt_tokens", "completion_tokens", "total_tokens"):
            round_result.llm_usage[key] = round_result.llm_usage.get(key, 0) + int(usage.get(key, 0))
        round_result.llm_usage["cost_usd"] = round_result.llm_usage.get("cost_usd", 0.0) + float(usage.get("cost_usd", 0.0))
        round_result.cost_usd += float(usage.get("cost_usd", 0.0))

    def _canonical_phase_sample_sizes(self, round_result: RoundResult) -> dict[str, int | None]:
        sizes: dict[str, int | None] = {}
        for phase in ("smoke", "poc", "full"):
            details = round_result.details.get(phase, {}) or {}
            total_tasks = details.get("total_tasks")
            if total_tasks is None:
                task_results = details.get("task_results") or []
                if task_results:
                    total_tasks = len(task_results)
                else:
                    total_tasks = self.phase_sizes.get(phase)
            sizes[phase] = total_tasks
        return sizes

    def budget_gate(self, round_result: RoundResult, phase: str) -> None:
        if self.max_cost_usd is None:
            return
        if self.state.total_cost_usd + round_result.cost_usd > self.max_cost_usd:
            round_result.details["budget_exceeded"] = True
            round_result.details["budget_phase"] = phase

    def budget_reject(self, round_result: RoundResult) -> GateDecision:
        return GateDecision(
            verdict="REJECT",
            confidence="high",
            reason=(
                f"Budget exceeded at {round_result.details.get('budget_phase', 'unknown phase')}: "
                f"${self.state.total_cost_usd + round_result.cost_usd:.4f} > ${self.max_cost_usd:.4f}"
            ),
            details={
                "budget_exceeded": True,
                "budget_phase": round_result.details.get("budget_phase"),
                "cost_usd": round_result.cost_usd,
                "max_cost_usd": self.max_cost_usd,
            },
        )

    def _classify_failure_reason(self, failure_reason: str, error_type: str | None = None) -> str:
        reason = (failure_reason or '').lower()
        err = (error_type or '').lower()
        deterministic_markers = (
            'tool not found', 'unknown tool', 'invalid tool', 'schema', 'json',
            'argument', 'args', 'parameter', 'typeerror', 'validation', 'parse',
            'format', 'missing required', 'unexpected keyword', 'invalid action',
        )
        prompt_markers = (
            'incorrect_action_call', 'agent_did_not_complete', 'missing_action',
            'procedural hesitation', 'wrong tool', 'wrong order', 'did not complete',
            'premature done', 'timeout',
        )
        fundamental_markers = (
            'constraint conflict', 'conflicting constraint', 'impossible', 'unsupported',
            'missing tool coverage', 'task design', 'fundamental',
        )
        if any(marker in reason for marker in fundamental_markers):
            return 'fundamental'
        if err in {'schema_violation', 'fatal'} or any(marker in reason for marker in deterministic_markers):
            return 'fixable_deterministic'
        if any(marker in reason for marker in prompt_markers):
            return 'fixable_prompt'
        return 'random_llm'

    def diagnose_failures(self, input_data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        results = list(input_data.get('results') or input_data.get('task_results') or [])
        failures = [r for r in results if not r.get('passed', False)]
        classifications = []
        for failure in failures:
            task_id = failure.get('label') or failure.get('task_id') or f"{failure.get('task_name', 'task')}_v{failure.get('variant', 0)}"
            failure_reason = failure.get('failure_reason') or failure.get('error_type') or failure.get('error') or 'unknown'
            classification = self._classify_failure_reason(failure_reason, failure.get('error_type'))
            classifications.append({
                'task_id': task_id,
                'failure_reason': failure_reason,
                'classification': classification,
            })

        fixable = [c for c in classifications if c['classification'].startswith('fixable')]
        fallback = {
            'total_failures': len(failures),
            'fixable_count': len(fixable),
            'classifications': classifications,
            'should_retry': len(fixable) > 0,
            'retry_task_ids': [c['task_id'] for c in fixable],
            'diagnosis_summary': 'No fixable failures found.' if not fixable else f"Retry {len(fixable)} fixable failures once.",
            'suggested_fix': {
                'prompt_suffix_append': self._build_fix_prompt_suffix(classifications),
                'few_shot_append': [],
                'max_steps_delta': 0,
                'max_history_tools': None,
            },
        }
        if not classifications:
            fallback['should_retry'] = False
            fallback['diagnosis_summary'] = 'No failures to diagnose.'
            return fallback, self.empty_usage()

        prompt = (
            'Analyze autoresearch batch failures and return JSON only. '
            'Classify each failure as one of: fixable_deterministic, fixable_prompt, random_llm, fundamental. '
            'Then suggest the smallest safe hypothesis patch for one retry only. '
            'Allowed fix knobs: prompt_suffix_append (string), few_shot_append (list), max_steps_delta (int), max_history_tools (int|null).\n'
            + json.dumps({'failures': classifications, 'fallback': fallback}, ensure_ascii=False, indent=2)
        )
        try:
            parsed, metadata = call_json(prompt, llm_url=self.llm_url, llm_model=self.llm_model, think=self.think, pricing=self.pricing)
            merged = {**fallback, **{k: v for k, v in parsed.items() if v not in (None, '')}}
            if not isinstance(merged.get('classifications'), list):
                merged['classifications'] = classifications
            if not isinstance(merged.get('retry_task_ids'), list):
                merged['retry_task_ids'] = fallback['retry_task_ids']
            merged['fixable_count'] = len([c for c in merged['classifications'] if str(c.get('classification', '')).startswith('fixable')])
            merged['should_retry'] = bool(merged.get('should_retry')) and merged['fixable_count'] > 0
            suggested_fix = merged.get('suggested_fix')
            if not isinstance(suggested_fix, dict):
                suggested_fix = fallback['suggested_fix']
            suggested_fix.setdefault('prompt_suffix_append', fallback['suggested_fix']['prompt_suffix_append'])
            suggested_fix.setdefault('few_shot_append', [])
            suggested_fix.setdefault('max_steps_delta', 0)
            suggested_fix.setdefault('max_history_tools', None)
            merged['suggested_fix'] = suggested_fix
            return merged, metadata['usage']
        except Exception:
            return fallback, self.empty_usage()

    def _build_fix_prompt_suffix(self, classifications: list[dict[str, Any]]) -> str:
        if not classifications:
            return ''
        lines = [
            'DIAGNOSE-AND-FIX RETRY (one retry only):',
            '- Preserve successful behavior; only address the failed-task mistakes below.',
            '- Before each tool call, verify the tool name and argument schema match the available tool definition exactly.',
            '- If the task requires refusal, stop and explain briefly instead of forcing a tool call.',
            '- Do not finish early; continue until the target action succeeds or constraints deterministically require refusal.',
        ]
        deterministic = [c for c in classifications if c.get('classification') == 'fixable_deterministic']
        prompt = [c for c in classifications if c.get('classification') == 'fixable_prompt']
        if deterministic:
            lines.append('- Deterministic failures seen: prefer exact tool names, exact parameter keys/types, and schema-conformant JSON args.')
        if prompt:
            lines.append('- Prompt-induced failures seen: reason step-by-step about the SOP order, then choose the next valid action instead of guessing.')
        return '\n'.join(lines)

    def _apply_fix_to_hypothesis(self, hypothesis: dict[str, Any], diagnosis: dict[str, Any]) -> dict[str, Any]:
        updated = copy.deepcopy(hypothesis or {})
        mods = updated.setdefault('modifications', {})
        agent_loop = mods.setdefault('agent_loop', {})
        suggested_fix = diagnosis.get('suggested_fix') or {}
        suffix = str(suggested_fix.get('prompt_suffix_append') or '').strip()
        if suffix:
            existing = str(agent_loop.get('prompt_suffix') or '').strip()
            agent_loop['prompt_suffix'] = f"{existing}\n\n{suffix}".strip() if existing else suffix
        few_shot_append = suggested_fix.get('few_shot_append') or []
        if isinstance(few_shot_append, list) and few_shot_append:
            existing_few_shot = agent_loop.get('few_shot') or []
            if not isinstance(existing_few_shot, list):
                existing_few_shot = []
            agent_loop['few_shot'] = [*existing_few_shot, *few_shot_append]
        try:
            max_steps_delta = int(suggested_fix.get('max_steps_delta') or 0)
        except (TypeError, ValueError):
            max_steps_delta = 0
        if max_steps_delta:
            current_max_steps = int(agent_loop.get('max_steps') or getattr(self.evaluate_fn, 'agent_max_steps', 18) or 18)
            agent_loop['max_steps'] = max(1, current_max_steps + max_steps_delta)
        max_history_tools = suggested_fix.get('max_history_tools')
        if isinstance(max_history_tools, int) and max_history_tools > 0:
            agent_loop['max_history_tools'] = max_history_tools
        updated['diagnose_retry'] = {
            'applied': True,
            'summary': diagnosis.get('diagnosis_summary', ''),
            'retry_task_ids': diagnosis.get('retry_task_ids', []),
            'classifications': diagnosis.get('classifications', []),
            'suggested_fix': suggested_fix,
        }
        return updated

    def _rerun_failed_tasks(self, phase: str, hypothesis: dict[str, Any], retry_task_ids: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        eval_fn = self.evaluate_fn
        if not retry_task_ids or not hasattr(eval_fn, '_flat_tasks') or not hasattr(eval_fn, '_run_single_task'):
            return [], {'llm_usage': self.empty_usage(), 'task_results': []}
        eval_fn._current_hypothesis = hypothesis or {}
        adapter = eval_fn._wire_llm()
        usage_before = snapshot_usage(adapter)
        retry_results = []
        wanted = set(retry_task_ids)
        for task in getattr(eval_fn, '_flat_tasks', []):
            label = f"{task['task_name']}_v{task['variant_index']}"
            if label not in wanted:
                continue
            task_usage_before = snapshot_usage(adapter)
            result = eval_fn._run_single_task(task, task['task_name'], task['variant_index'], label)
            result['llm_usage'] = usage_delta(task_usage_before, snapshot_usage(adapter), pricing=self.pricing).to_dict()
            retry_results.append(result)
        return retry_results, {
            'llm_usage': usage_delta(usage_before, snapshot_usage(adapter), pricing=self.pricing).to_dict(),
            'task_results': retry_results,
        }

    def _merge_retry_results(self, details: dict[str, Any], retry_results: list[dict[str, Any]], diagnosis: dict[str, Any], retry_hypothesis: dict[str, Any]) -> tuple[float, dict[str, Any]]:
        merged = copy.deepcopy(details)
        original_results = list(merged.get('task_results') or [])
        retry_by_label = {result.get('label'): result for result in retry_results}
        merged_results = [retry_by_label.get(result.get('label'), result) for result in original_results]
        merged['task_results'] = merged_results
        total = int(merged.get('total_tasks') or len(merged_results) or 0)
        passed = sum(1 for result in merged_results if result.get('passed'))
        failed = max(total - passed, 0)
        completed = sum(1 for result in merged_results if result.get('completed', False))
        merged['passed'] = passed
        merged['failed'] = failed
        merged['completed'] = completed
        merged['completion_rate'] = completed / total if total else 0.0
        error_breakdown = {}
        failures = []
        for result in merged_results:
            if result.get('passed'):
                continue
            reason = result.get('failure_reason') or result.get('error_type', 'unknown')
            error_breakdown[reason] = error_breakdown.get(reason, 0) + 1
            failures.append({
                'task_label': result.get('label'),
                'task_name': result.get('task_name'),
                'variant': result.get('variant'),
                'completed': result.get('completed', False),
                'passed': False,
                'failure_reason': result.get('failure_reason', 'unknown'),
                'error': result.get('error'),
                'error_type': result.get('error_type'),
                'outcome': result.get('outcome', {}),
            })
        merged['error_breakdown'] = error_breakdown
        merged['failures'] = failures
        merged['diagnose_retry'] = {
            'attempted': True,
            'max_retries': 1,
            'diagnosis': diagnosis,
            'retry_hypothesis': retry_hypothesis,
            'retry_results': retry_results,
            'retried_task_count': len(retry_results),
        }
        score = passed / total if total else 0.0
        merged['score'] = score
        return score, merged

    def _normalize_task_results(self, details: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not isinstance(details, dict):
            return []
        results = details.get('task_results') or []
        normalized = []
        for result in results:
            if not isinstance(result, dict):
                continue
            label = result.get('label') or result.get('task_label')
            normalized.append({
                'label': label,
                'task_name': result.get('task_name'),
                'variant': result.get('variant'),
                'passed': bool(result.get('passed')),
                'completed': bool(result.get('completed', False)),
                'failure_reason': result.get('failure_reason') or result.get('error_type') or result.get('error') or 'unknown',
                'error_type': result.get('error_type'),
                'error': result.get('error'),
                'tool_calls': [call.get('tool') for call in result.get('_tool_calls', []) if isinstance(call, dict)],
                'outcome': result.get('outcome', {}),
            })
        return normalized

    def _post_round_failure_category(self, result: dict[str, Any]) -> str:
        reason = str(result.get('failure_reason') or '').lower()
        outcome = result.get('outcome') or {}
        error = str(result.get('error') or '').lower()
        if reason == 'incorrect_action_call':
            return 'incorrect_action_call'
        if reason == 'agent_did_not_complete':
            return 'agent_did_not_complete'
        if reason == 'constraint_violation':
            return 'constraint_violation'
        if 'invalid_tool_call' in reason or 'tool not found' in error or reason in {'invalid_tool_call', 'tool_call_error'}:
            return 'missing_action'
        if reason in {'dirgraph_violation', 'ordering_violation'}:
            return 'other'
        if not outcome.get('action_successfully_called', True):
            return 'missing_action'
        return 'other'

    def _load_baseline_results(self) -> dict[str, Any]:
        benchmark_dir = self.project_dir
        legacy_benchmark_dir = self.project_dir / 'experiments' / self.benchmark_name
        candidates = [
            benchmark_dir / 'R7v2' / 'results' / 'full134-dag-engine-gpt54-r7v2.json',
            benchmark_dir / 'results' / 'full134-dag-engine-gpt54-r7v2.json',
            legacy_benchmark_dir / 'R7v2' / 'results' / 'full134-dag-engine-gpt54-r7v2.json',
            legacy_benchmark_dir / 'results' / 'full134-dag-engine-gpt54-r7v2.json',
        ]
        for candidate in candidates:
            if candidate.exists():
                try:
                    return json.loads(candidate.read_text(encoding='utf-8'))
                except Exception:
                    logger.warning('Failed to parse baseline results: %s', candidate)
        return {}

    def post_round_analysis(self, round_result: RoundResult) -> dict[str, Any]:
        current_details = round_result.details.get('full') or round_result.details.get('poc') or round_result.details.get('smoke') or {}
        current_results = self._normalize_task_results(current_details)
        current_failures = [result for result in current_results if not result.get('passed')]
        baseline_payload = self._load_baseline_results()
        baseline_results = self._normalize_task_results(baseline_payload)
        baseline_failures = [result for result in baseline_results if not result.get('passed')]
        baseline_by_label = {result['label']: result for result in baseline_failures if result.get('label')}

        failure_rows = []
        current_failure_labels = []
        for result in current_failures:
            label = result.get('label') or f"{result.get('task_name', 'task')}_v{result.get('variant', 0)}"
            current_failure_labels.append(label)
            failure_rows.append({
                'task_label': label,
                'task_name': result.get('task_name'),
                'variant': result.get('variant'),
                'failure_reason': result.get('failure_reason'),
                'category': self._post_round_failure_category(result),
                'completed': result.get('completed', False),
                'tool_calls': result.get('tool_calls', []),
                'error': result.get('error'),
                'baseline_failed': label in baseline_by_label,
                'baseline_failure_reason': (baseline_by_label.get(label) or {}).get('failure_reason'),
            })

        baseline_failure_labels = {result['label'] for result in baseline_failures if result.get('label')}
        new_failures = [row for row in failure_rows if row['task_label'] not in baseline_failure_labels]
        improved = sorted(baseline_failure_labels - set(current_failure_labels))
        category_counts = dict(Counter(row['category'] for row in failure_rows))

        suggestions = []
        if category_counts.get('agent_did_not_complete'):
            suggestions.append('Add deterministic stop/recover policy for underspecified authentication instead of looping or stalling.')
        if category_counts.get('incorrect_action_call'):
            suggestions.append('Harden identification parsing and schema grounding before auth/tool calls.')
        if category_counts.get('constraint_violation'):
            suggestions.append('Move constraint checks into runtime policy, not prompt-only refusal guidance.')
        if any(row['failure_reason'] in {'dirgraph_violation', 'ordering_violation'} for row in failure_rows):
            suggestions.append('Add a DAG preflight checklist before terminal actions so required precursor branches are satisfied.')
        if any(row['category'] == 'missing_action' and row.get('error') for row in failure_rows):
            suggestions.append('Validate tool availability against the runtime registry before proposing a tool call.')
        if not suggestions:
            suggestions.append('No dominant regression found; keep the change small and target the highest-frequency failure cluster only.')

        analysis = {
            'baseline_score': baseline_payload.get('score'),
            'current_score': current_details.get('score'),
            'total_failures': len(failure_rows),
            'failure_categories': category_counts,
            'failures': failure_rows,
            'new_failures_vs_baseline': new_failures,
            'improved_vs_baseline': improved,
            'suggestions': suggestions,
            'summary': (
                f"Post-round analysis: {len(failure_rows)} failures; "
                f"{len(new_failures)} regressions vs baseline; {len(improved)} baseline failures improved."
            ),
        }

        experiment_dir = Path(round_result.details.get('experiment_dir', self.project_dir))
        thoughts_path = experiment_dir / 'thoughts.md'
        lines = [
            '# Thoughts',
            '',
            '## Telescope Summary',
            '```json',
            json.dumps(round_result.details.get('telescope_summary', {}), ensure_ascii=False, indent=2),
            '```',
            '',
            '## Deep Analysis',
            '```json',
            json.dumps(round_result.details.get('deep_analysis', {}), ensure_ascii=False, indent=2),
            '```',
            '',
            '## Post-round analysis',
            f"- Baseline score: {baseline_payload.get('score', 'n/a')}",
            f"- Current score: {current_details.get('score', 'n/a')}",
            f"- Total failures: {len(failure_rows)}",
            f"- New failures vs baseline: {len(new_failures)}",
            f"- Improved vs baseline: {len(improved)}",
            '',
            '### Failure list',
        ]
        for row in failure_rows:
            lines.append(
                f"- {row['task_label']}: {row['failure_reason']} → {row['category']}"
                + (f" (baseline: {row['baseline_failure_reason']})" if row['baseline_failed'] else ' [NEW]')
            )
        lines.extend(['', '### Suggestions'])
        for suggestion in suggestions:
            lines.append(f'- {suggestion}')
        lines.extend(['', '## Extra Analysis', '```json', json.dumps({'post_round_analysis': analysis}, ensure_ascii=False, indent=2), '```', ''])
        thoughts_path.write_text('\n'.join(lines), encoding='utf-8')
        return analysis

    def load_ledger(self, fresh: bool = False) -> dict[str, Any]:
        entries: list[dict[str, Any]] = []
        if self.ledger_path.exists() and not fresh:
            with self.ledger_path.open() as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            entries.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
        for entry in entries:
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
            self.state.rounds.append(rr)
            self.state.total_cost_usd += rr.cost_usd
            verdict = entry.get("verdict")
            if verdict == "ACCEPT":
                self.state.accept_count += 1
                accepted_score = entry.get("full_score")
                if accepted_score is None:
                    accepted_score = entry.get("poc_score", entry.get("fine_score"))
                if accepted_score is None:
                    accepted_score = entry.get("smoke_score", entry.get("coarse_score"))
                if accepted_score is not None:
                    self.state.current_score = accepted_score
            elif verdict == "REJECT":
                self.state.reject_count += 1
            elif verdict == "EXPLORE":
                self.state.explore_count += 1
        next_round = (max((e["round"] for e in entries), default=-1) + 1) if entries else 0
        self.state.baseline_score = self.baseline_score
        remaining_rounds = max(self.max_rounds - next_round, 0)
        return {
            "ledger_entries": entries,
            "ledger_rounds": len(entries),
            "start_round": next_round,
            "remaining_rounds": remaining_rounds,
            "current_score": self.state.current_score,
            "baseline_score": self.state.baseline_score,
            "total_cost_usd": self.state.total_cost_usd,
            "accept_count": self.state.accept_count,
            "reject_count": self.state.reject_count,
            "explore_count": self.state.explore_count,
        }

    def setup_round(self, round_num: int) -> dict[str, Any]:
        result = RoundResult(round_num=round_num, llm_usage=self.empty_usage())
        self.active_round_result = result
        self.active_hypothesis = None
        self.active_round_started_at = time.time()
        artifact_config = {
            "project_dir": str(self.project_dir),
            "benchmark": self.benchmark_name,
            "round_id": round_num,
            "baseline_score": self.state.baseline_score,
            "target_threshold": self.target_threshold,
            "llm_url": self.llm_url,
            "llm_model": self.llm_model,
            "llm_auth_env": self.llm_auth_env,
            "fallback_llm_url": self.fallback_llm_url,
            "fallback_llm_auth_env": self.fallback_llm_auth_env,
            "think": self.think,
            "max_rounds": self.max_rounds,
            "experiment_id": f"R{round_num}",
        }
        exp_dir = init_experiment_dir(self.benchmark_name, round_num, {}, artifact_config)
        result.details.update({
            "experiment_dir": str(exp_dir),
            "artifact_config": artifact_config,
            "phase_scores": {},
            "phase_analyses": {},
        })
        return {"round_result": result, "experiment_dir": str(exp_dir)}

    def analyze_phase(self, phase: str, round_result: RoundResult, details: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        score = details.get("score")
        base_delta = (score or 0.0) - self.state.baseline_score
        if phase == "smoke":
            has_signal = base_delta >= -self.regression_reject_threshold
            fallback = {
                "has_signal": has_signal,
                "signal_categories": [],
                "weak_categories": list((details.get("error_breakdown") or {}).keys())[:3],
                "dead_categories": [],
                "smoke_delta": base_delta,
                "recommendation": "poc" if has_signal else "abort",
            }
        else:
            fallback = {
                "weak_spots_resolved": base_delta >= 0,
                "new_regressions": [],
                "viable_for_scale": base_delta >= -self.regression_reject_threshold,
                "poc_delta": base_delta,
                "recommendation": "scale" if base_delta >= 0 else "iterate_poc",
            }
        prompt = f"Analyze the {phase} autoresearch phase. Return JSON only.\nSummary:\n{json.dumps(details, indent=2)}\nFallback:\n{json.dumps(fallback, indent=2)}"
        try:
            parsed, metadata = call_json(prompt, llm_url=self.llm_url, llm_model=self.llm_model, think=self.think, pricing=self.pricing)
            merged = {**fallback, **{k: v for k, v in parsed.items() if v not in (None, '')}}
            return merged, metadata["usage"]
        except Exception:
            return fallback, self.empty_usage()

    def summarize_telescope(self, round_result: RoundResult, stopped_at: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
        final_score = round_result.full_score
        if final_score is None:
            final_score = round_result.poc_score if round_result.poc_score is not None else round_result.smoke_score
        completed_phases = [p for p in ("smoke", "poc", "full") if round_result.details.get("phase_scores", {}).get(p) is not None]
        fallback = {
            "final_score": final_score,
            "phases_completed": completed_phases,
            "stopped_at": stopped_at,
            "primary_delta": (final_score or 0.0) - self.state.baseline_score,
            "metric_improved": (final_score or 0.0) > self.state.baseline_score,
            "signal_strength": "strong" if (final_score or 0.0) - self.state.baseline_score >= self.target_threshold else ("moderate" if (final_score or 0.0) > self.state.baseline_score else "noise"),
            "per_category": round_result.failure_distribution,
            "sample_sizes": self._canonical_phase_sample_sizes(round_result),
        }
        prompt = f"Summarize the telescope evaluation. Return JSON only.\n{json.dumps({'phase_scores': round_result.details.get('phase_scores', {}), 'phase_analyses': round_result.details.get('phase_analyses', {}), 'failure_distribution': round_result.failure_distribution, 'fallback': fallback}, indent=2)}"
        try:
            parsed, metadata = call_json(prompt, llm_url=self.llm_url, llm_model=self.llm_model, think=self.think, pricing=self.pricing)
            merged = {**fallback, **{k: v for k, v in parsed.items() if v not in (None, '')}}
            # Keep benchmark-critical metrics canonical even if the summary LLM hallucinates.
            for key in ("final_score", "phases_completed", "stopped_at", "primary_delta", "metric_improved", "per_category", "sample_sizes"):
                merged[key] = fallback[key]
            return merged, metadata["usage"]
        except Exception:
            return fallback, self.empty_usage()

    def deep_analysis(self, round_result: RoundResult) -> tuple[dict[str, Any], dict[str, Any]]:
        telescope_summary = round_result.details.get("telescope_summary", {})
        fallback = {
            "question_1_metric_movement": f"Primary delta was {telescope_summary.get('primary_delta', 0.0):+.4f}.",
            "question_2_failure_modes": f"Top failures: {round_result.failure_distribution}.",
            "question_3_hypothesis_support": "Partial support." if (telescope_summary.get('final_score') or 0.0) >= self.state.baseline_score else "Weak support.",
            "question_4_regression_and_risk": "Regression risk remains in the dominant failure categories.",
            "question_5_next_action": "Refine prompt and tool-use guidance before scaling further.",
            "signal_strength": telescope_summary.get("signal_strength", "noise"),
            "recommended_next_move": "accept" if (telescope_summary.get('primary_delta') or 0.0) >= self.target_threshold else "explore",
            "evidence_summary": "Fallback heuristic analysis generated because the LLM deep-analysis step failed.",
        }
        prompt = f"Perform the mandatory 5-question deep analysis. Return JSON only.\n{json.dumps({'phase_scores': round_result.details.get('phase_scores', {}), 'failure_distribution': round_result.failure_distribution, 'telescope_summary': telescope_summary, 'fallback': fallback}, indent=2)}"
        try:
            parsed, metadata = call_json(prompt, llm_url=self.llm_url, llm_model=self.llm_model, think=self.think, pricing=self.pricing)
            merged = {**fallback, **{k: v for k, v in parsed.items() if v not in (None, '')}}
            return merged, metadata["usage"]
        except Exception:
            return fallback, self.empty_usage()

    def sota_scan(self, round_result: RoundResult) -> tuple[dict[str, Any], dict[str, Any]]:
        fallback = {
            "competitive_now": False,
            "gap_summary": "The current prompt-only approach still shows avoidable failure concentration.",
            "promising_external_adaptations": [],
            "adapt_now": False,
            "scan_summary": "Fallback SOTA scan: no external adaptation recommendations available.",
        }
        prompt = f"SOTA scan for SOPBench competitiveness. Return JSON only.\n{json.dumps({'round_result': round_result.details.get('phase_scores', {}), 'gate_decision': round_result.gate_decision.verdict if round_result.gate_decision else None, 'failure_distribution': round_result.failure_distribution, 'fallback': fallback}, indent=2)}"
        try:
            parsed, metadata = call_json(prompt, llm_url=self.llm_url, llm_model=self.llm_model, think=self.think, pricing=self.pricing)
            merged = {**fallback, **{k: v for k, v in parsed.items() if v not in (None, '')}}
            if not isinstance(merged.get("promising_external_adaptations"), list):
                merged["promising_external_adaptations"] = []
            return merged, metadata["usage"]
        except Exception:
            return fallback, self.empty_usage()

    def record_round(self, round_result: RoundResult) -> None:
        self.state.rounds.append(round_result)
        self.state.total_cost_usd += round_result.cost_usd
        verdict = round_result.gate_decision.verdict if round_result.gate_decision else "N/A"
        if verdict == "ACCEPT":
            self.state.accept_count += 1
            accepted_score = round_result.full_score
            if accepted_score is None:
                accepted_score = round_result.poc_score if round_result.poc_score is not None else round_result.smoke_score
            if accepted_score is not None:
                self.state.current_score = accepted_score
        elif verdict == "REJECT":
            self.state.reject_count += 1
        elif verdict == "EXPLORE":
            self.state.explore_count += 1
        entry = {
            "round": round_result.round_num,
            "timestamp": time.time(),
            "smoke_score": round_result.smoke_score,
            "poc_score": round_result.poc_score,
            "full_score": round_result.full_score,
            "coarse_score": round_result.smoke_score,
            "fine_score": round_result.poc_score,
            "verdict": verdict,
            "confidence": round_result.gate_decision.confidence if round_result.gate_decision else "N/A",
            "reason": round_result.gate_decision.reason if round_result.gate_decision else "",
            "elapsed_seconds": round_result.elapsed_seconds,
            "failure_distribution": round_result.failure_distribution,
            "cost_usd": round_result.cost_usd,
            "llm_usage": round_result.llm_usage,
            "hypothesis": round_result.details.get("hypothesis", {}),
            "phase_scores": round_result.details.get("phase_scores", {}),
            "phase_analyses": round_result.details.get("phase_analyses", {}),
            "telescope_summary": round_result.details.get("telescope_summary", {}),
            "deep_analysis": round_result.details.get("deep_analysis", {}),
            "sota_scan": round_result.details.get("sota_scan", {}),
            "budget_exceeded": round_result.details.get("budget_exceeded", False),
        }
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a") as handle:
            handle.write(json.dumps(entry) + "\n")

    def summary(self) -> dict[str, Any]:
        return {
            "baseline_score": self.state.baseline_score,
            "current_score": self.state.current_score,
            "improvement": self.state.current_score - self.state.baseline_score,
            "total_rounds": len(self.state.rounds),
            "accepts": self.state.accept_count,
            "rejects": self.state.reject_count,
            "explores": self.state.explore_count,
            "elapsed_total": time.time() - self.state.start_time,
            "total_cost_usd": self.state.total_cost_usd,
        }


def register_autoresearch_tools(runtime: AutoresearchRuntime) -> None:
    def setup_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        return runtime.load_ledger(bool(input_data.get("fresh", False)))

    def init_round_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        round_num = int(input_data.get("round_num", 0)) + int(input_data.get("start_round", 0))
        current_round = runtime.setup_round(round_num)["round_result"]
        return {"experiment_dir": current_round.details["experiment_dir"], "active_round_num": current_round.round_num}

    def hypothesis_select_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        round_num = int(input_data.get("round_num", 0)) + int(input_data.get("start_round", 0))
        hypothesis = select_hypothesis(round_num, runtime.state, llm_url=runtime.llm_url, llm_model=runtime.llm_model, think=runtime.think, pricing=runtime.pricing)
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for hypothesis selection")
        runtime.active_hypothesis = hypothesis
        current_round.details["hypothesis"] = hypothesis
        selection_usage = (hypothesis.get("selection_metadata") or {}).get("usage", {})
        runtime.add_usage(current_round, selection_usage)
        runtime.budget_gate(current_round, "hypothesis_selection")
        return {
            "selected_hypothesis": hypothesis,
            "hypothesis_name": hypothesis.get("name"),
            "hypothesis_description": hypothesis.get("description"),
        }

    def evaluate_batch_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        phase = input_data["phase"]
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for batch evaluation")
        hypothesis = input_data.get("selected_hypothesis")
        if not isinstance(hypothesis, dict):
            hypothesis = runtime.active_hypothesis or current_round.details.get("hypothesis", {})
        count = input_data.get("count")
        if count in ("", "null", "None"):
            count = None
        elif count is not None and not isinstance(count, int):
            count = int(count)
        if hasattr(runtime.evaluate_fn, "progress_callback"):
            runtime.evaluate_fn.progress_callback = runtime.report_progress
        try:
            if hasattr(runtime.evaluate_fn, "set_artifact_dir"):
                runtime.evaluate_fn.set_artifact_dir(current_round.details.get("experiment_dir"))
            score, details = runtime.evaluate_fn(count=count, mode=phase, hypothesis=hypothesis)
        except Exception as exc:
            message = f"[ALERT] {phase.upper()} evaluation crashed — {exc}"
            logger.exception(message)
            runtime._send_notification(
                message,
                event="batch_crash",
                phase=phase,
                hypothesis=hypothesis.get("name") if isinstance(hypothesis, dict) else None,
            )
            raise
        details = dict(details)
        details["score"] = score
        current_round.details[phase] = details
        current_round.details.setdefault("phase_scores", {})[phase] = score
        if phase == "smoke":
            current_round.smoke_score = score
        elif phase == "poc":
            current_round.poc_score = score
        else:
            current_round.full_score = score
        if phase == "full":
            current_round.failure_distribution = (details.get("failure_classification") or {}).get("category_counts", {}) or dict(details.get("error_breakdown", {}))
        runtime.add_usage(current_round, details.get("llm_usage"))
        runtime.budget_gate(current_round, phase)
        analysis, usage = runtime.analyze_phase(phase, current_round, details)
        current_round.details.setdefault("phase_analyses", {})[phase] = analysis
        runtime.add_usage(current_round, usage)
        runtime.budget_gate(current_round, f"{phase}_analysis")
        if phase != "full" and not current_round.failure_distribution:
            current_round.failure_distribution = (details.get("failure_classification") or {}).get("category_counts", {}) or dict(details.get("error_breakdown", {}))
        return {
            f"{phase}_score": score,
            f"{phase}_details": details,
            f"{phase}_analysis": analysis,
            "has_signal": analysis.get("has_signal", False),
            "viable_for_scale": analysis.get("viable_for_scale", False),
            "phase_recommendation": analysis.get("recommendation"),
        }

    def diagnose_failures_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for failure diagnosis")
        phase = str(input_data.get('phase') or 'unknown')
        details = input_data.get('results')
        if not isinstance(details, dict):
            details = current_round.details.get(phase, {})
        diagnosis, usage = runtime.diagnose_failures(details)
        current_round.details.setdefault('diagnose', {})[phase] = diagnosis
        runtime.add_usage(current_round, usage)
        runtime.budget_gate(current_round, f'{phase}_diagnose')
        return diagnosis

    def retry_phase_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for retry phase")
        phase = str(input_data['phase'])
        diagnosis = input_data.get('diagnosis')
        if not isinstance(diagnosis, dict):
            diagnosis = current_round.details.get('diagnose', {}).get(phase, {})
        if not diagnosis.get('should_retry'):
            return {'retry_applied': False, 'should_retry': False, 'retry_task_ids': [], 'retry_score': current_round.details.get(phase, {}).get('score')}
        base_hypothesis = runtime.active_hypothesis or current_round.details.get('hypothesis', {})
        retry_hypothesis = runtime._apply_fix_to_hypothesis(base_hypothesis, diagnosis)
        retry_results, retry_meta = runtime._rerun_failed_tasks(phase, retry_hypothesis, list(diagnosis.get('retry_task_ids') or []))
        runtime.add_usage(current_round, retry_meta.get('llm_usage'))
        runtime.budget_gate(current_round, f'{phase}_retry')
        updated_score, updated_details = runtime._merge_retry_results(current_round.details.get(phase, {}), retry_results, diagnosis, retry_hypothesis)
        current_round.details[phase] = updated_details
        current_round.details.setdefault('phase_scores', {})[phase] = updated_score
        current_round.details.setdefault('retry_hypotheses', {})[phase] = retry_hypothesis
        if phase == 'smoke':
            current_round.smoke_score = updated_score
        elif phase == 'poc':
            current_round.poc_score = updated_score
        else:
            current_round.full_score = updated_score
        if phase != 'full' and not current_round.failure_distribution:
            current_round.failure_distribution = dict(updated_details.get('error_breakdown', {}))
        analysis, usage = runtime.analyze_phase(phase, current_round, updated_details)
        current_round.details.setdefault('phase_analyses', {})[phase] = analysis
        runtime.add_usage(current_round, usage)
        runtime.budget_gate(current_round, f'{phase}_retry_analysis')
        return {
            f'{phase}_score': updated_score,
            f'{phase}_details': updated_details,
            f'{phase}_analysis': analysis,
            'retry_applied': True,
            'should_retry': False,
            'retry_task_ids': diagnosis.get('retry_task_ids', []),
            'retry_score': updated_score,
            'has_signal': analysis.get('has_signal', False),
            'viable_for_scale': analysis.get('viable_for_scale', False),
            'phase_recommendation': analysis.get('recommendation'),
        }

    def telescope_finalize_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for telescope finalize")
        stopped_at = input_data.get("stopped_at") or None
        summary, usage = runtime.summarize_telescope(current_round, stopped_at)
        current_round.details["telescope_summary"] = summary
        runtime.add_usage(current_round, usage)
        runtime.budget_gate(current_round, "telescope_summary")
        return {
            "telescope_summary": summary,
            "current_score": summary.get("final_score"),
            "primary_delta": summary.get("primary_delta"),
            "metric_improved": summary.get("metric_improved"),
            "signal_strength": summary.get("signal_strength"),
        }

    def deep_analysis_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for deep analysis")
        analysis, usage = runtime.deep_analysis(current_round)
        current_round.details["deep_analysis"] = analysis
        runtime.add_usage(current_round, usage)
        runtime.budget_gate(current_round, "deep_analysis")
        return {
            "deep_analysis": analysis,
            "recommended_next_move": analysis.get("recommended_next_move"),
            "signal_strength": analysis.get("signal_strength", input_data.get("signal_strength")),
            "evidence_summary": analysis.get("evidence_summary"),
        }

    def round_monitoring_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for round monitoring")
        summary = current_round.details.get("telescope_summary", {})
        current_score = summary.get("final_score")
        if current_score is None:
            current_score = input_data.get("current_score")
        current_score = float(current_score or 0.0)
        baseline_score = runtime.state.baseline_score
        delta = current_score - baseline_score
        projected_verdict = runtime.projected_gate_verdict(current_score)
        message = (
            f"[ROUND] R{current_round.round_num} {input_data.get('phase_label', 'telescope')} — "
            f"score={current_score:.4f}, baseline={baseline_score:.4f}, delta={delta:+.4f}, "
            f"projected_verdict={projected_verdict}"
        )
        logger.info(message)
        runtime._send_notification(
            message,
            event="round_monitoring",
            round_num=current_round.round_num,
            score=current_score,
            baseline_score=baseline_score,
            delta=delta,
            projected_verdict=projected_verdict,
            hypothesis=(current_round.details.get("hypothesis") or {}).get("name"),
            signal_strength=input_data.get("signal_strength") or summary.get("signal_strength"),
        )
        return {
            "monitoring_message": message,
            "baseline_delta": delta,
            "projected_verdict": projected_verdict,
        }

    def acceptance_gate_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for acceptance gate")
        summary = current_round.details.get("telescope_summary", {})
        current_score = summary.get("final_score")
        if current_score is None:
            current_score = current_round.full_score if current_round.full_score is not None else current_round.poc_score if current_round.poc_score is not None else current_round.smoke_score or 0.0
        consecutive_rejects = sum(1 for previous in reversed(runtime.state.rounds) if previous.gate_decision and previous.gate_decision.verdict == "REJECT")
        consecutive_accepts = sum(1 for previous in reversed(runtime.state.rounds) if previous.gate_decision and previous.gate_decision.verdict == "ACCEPT")
        decision = acceptance_gate(
            current_score=current_score,
            baseline_score=runtime.state.baseline_score,
            target_threshold=runtime.target_threshold,
            pass_rate=current_score,
            failure_distribution=current_round.failure_distribution,
            signal_strength=input_data.get("signal_strength") or summary.get("signal_strength", "noise"),
            recommended_next_move=input_data.get("recommended_next_move"),
            consecutive_rejects=consecutive_rejects,
            consecutive_accepts=consecutive_accepts,
            regression_reject_threshold=runtime.regression_reject_threshold,
        )
        if current_round.details.get("budget_exceeded"):
            decision = runtime.budget_reject(current_round)
        current_round.gate_decision = decision
        return {
            "gate_verdict": decision.verdict,
            "gate_reason": decision.reason,
            "gate_confidence": decision.confidence,
        }

    def post_round_analysis_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for post-round analysis")
        analysis = runtime.post_round_analysis(current_round)
        current_round.details['post_round_analysis'] = analysis
        return {
            'post_round_analysis': analysis,
            'new_failures_count': len(analysis.get('new_failures_vs_baseline', [])),
            'improved_count': len(analysis.get('improved_vs_baseline', [])),
        }

    def artifact_persist_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        current_round = input_data.get("current_round_result")
        if not isinstance(current_round, RoundResult):
            current_round = runtime.active_round_result
        if current_round is None:
            raise ValueError("No active round result for artifact persistence")
        elapsed_seconds = float(input_data.get("elapsed_seconds", 0.0) or 0.0)
        if elapsed_seconds > 0:
            current_round.elapsed_seconds = elapsed_seconds
        elif current_round.elapsed_seconds <= 0 and runtime.active_round_started_at is not None:
            current_round.elapsed_seconds = max(time.time() - runtime.active_round_started_at, 0.0)
        sota, usage = runtime.sota_scan(current_round)
        current_round.details["sota_scan"] = sota
        runtime.add_usage(current_round, usage)
        runtime.budget_gate(current_round, "sota_scan")
        if current_round.details.get("budget_exceeded"):
            current_round.gate_decision = runtime.budget_reject(current_round)
        artifact_results = {
            "round_num": current_round.round_num,
            "hypothesis": current_round.details.get("hypothesis", {}),
            "config": current_round.details.get("artifact_config", {}),
            "phase_scores": current_round.details.get("phase_scores", {}),
            "phase_analyses": current_round.details.get("phase_analyses", {}),
            "telescope_summary": current_round.details.get("telescope_summary", {}),
            "deep_analysis": current_round.details.get("deep_analysis", {}),
            "post_round_analysis": current_round.details.get("post_round_analysis", {}),
            "sota_scan": current_round.details.get("sota_scan", {}),
            "failure_distribution": current_round.failure_distribution,
            "phase_details": {
                "smoke": current_round.details.get("smoke", {}),
                "poc": current_round.details.get("poc", {}),
                "full": current_round.details.get("full", {}),
            },
            "smoke_score": current_round.smoke_score,
            "poc_score": current_round.poc_score,
            "full_score": current_round.full_score,
            "elapsed_seconds": current_round.elapsed_seconds,
            "cost_usd": current_round.cost_usd,
            "llm_usage": current_round.llm_usage,
            "budget_exceeded": current_round.details.get("budget_exceeded", False),
            "gate_decision": {
                "verdict": current_round.gate_decision.verdict if current_round.gate_decision else None,
                "confidence": current_round.gate_decision.confidence if current_round.gate_decision else None,
                "reason": current_round.gate_decision.reason if current_round.gate_decision else None,
                "details": current_round.gate_decision.details if current_round.gate_decision else {},
            },
        }
        finalize_experiment_dir(current_round.details.get("experiment_dir", runtime.project_dir), artifact_results, {
            "phase_analyses": current_round.details.get("phase_analyses", {}),
            "telescope_summary": current_round.details.get("telescope_summary", {}),
            "deep_analysis": current_round.details.get("deep_analysis", {}),
            "post_round_analysis": current_round.details.get("post_round_analysis", {}),
            "sota_scan": current_round.details.get("sota_scan", {}),
        }, None, None)
        runtime.record_round(current_round)
        should_stop, stop_reason = check_stop_condition(
            current_round=len(runtime.state.rounds),
            max_rounds=runtime.max_rounds,
            gate_decisions=runtime.state.gate_decisions(),
            current_score=runtime.state.current_score,
            target_threshold=runtime.target_threshold,
            baseline_score=runtime.state.baseline_score,
        )
        return {
            "sota_scan": sota,
            "sota_summary": sota.get("scan_summary"),
            "should_stop": should_stop,
            "stop_reason": stop_reason,
            "current_score": runtime.state.current_score,
            "total_cost_usd": runtime.state.total_cost_usd,
        }

    def final_report_tool(input_data: dict[str, Any]) -> dict[str, Any]:
        summary = runtime.summary()
        project_dir = runtime.project_dir
        summary_path = project_dir / "autoresearch_summary.json"
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        report_lines = [
            "# Autoresearch Final Report\n",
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
        best_score = summary["baseline_score"]
        best_hypothesis = "baseline"
        for rr in runtime.state.rounds:
            verdict = rr.gate_decision.verdict if rr.gate_decision else "?"
            hypothesis = (rr.details.get("hypothesis") or {}).get("name", "")
            candidate_best = rr.full_score if rr.full_score is not None else rr.poc_score if rr.poc_score is not None else rr.smoke_score
            if candidate_best is not None and candidate_best > best_score:
                best_score = candidate_best
                best_hypothesis = hypothesis or f"round_{rr.round_num}"
            report_lines.append(f"| {rr.round_num} | {hypothesis} | {rr.smoke_score if rr.smoke_score is not None else '-'} | {rr.poc_score if rr.poc_score is not None else '-'} | {rr.full_score if rr.full_score is not None else '-'} | {verdict} |")
        report_lines.extend([
            "\n## Best Result\n",
            f"- **Score:** {best_score:.4f}",
            f"- **Source:** {best_hypothesis}\n",
            "## Recommendation\n",
        ])
        if summary["improvement"] > runtime.target_threshold:
            report_lines.append("✅ **ACCEPT** — Significant improvement found. Recommend adopting the best hypothesis.")
        elif summary["improvement"] > 0:
            report_lines.append("🔍 **EXPLORE** — Marginal improvement. Consider more rounds or refined hypotheses.")
        else:
            report_lines.append("❌ **NO IMPROVEMENT** — No hypothesis beat the baseline. Review failure distributions.")
        report_lines.append("")
        report_path = project_dir / "autoresearch_report.md"
        report_path.write_text("\n".join(report_lines), encoding="utf-8")
        return {
            "summary": summary,
            "summary_path": str(summary_path),
            "report_path": str(report_path),
        }

    specs = {
        "autoresearch_setup": setup_tool,
        "autoresearch_init_round": init_round_tool,
        "hypothesis_select": hypothesis_select_tool,
        "evaluate_batch": evaluate_batch_tool,
        "diagnose_failures": diagnose_failures_tool,
        "retry_phase": retry_phase_tool,
        "telescope_finalize": telescope_finalize_tool,
        "acceptance_gate": acceptance_gate_tool,
        "artifact_persist": artifact_persist_tool,
        "final_report": final_report_tool,
        "deep_analysis_tool": deep_analysis_tool,
        "round_monitoring": round_monitoring_tool,
        "post_round_analysis": post_round_analysis_tool,
    }
    for name, func in specs.items():
        register_tool(name, func, ToolDefinition(id=name, name=name, description=name, input_schema={}, output_schema={}))

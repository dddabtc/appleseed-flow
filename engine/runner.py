"""Appleseed Flow Runner — execute a validated flow definition.

Core execution loop with SQLite checkpointing, hook integration,
and resume-from-checkpoint support.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from pathlib import Path
from typing import Any

from engine.budget import resolve_step_budget
from engine.errors import BudgetExceededError, ErrorType, FlowError
from engine.hooks.doom_loop import DoomLoopDetector, doom_loop_hook
from engine.hooks.log_io import log_io_hook
from engine.persistence import PersistenceManager
from engine.hooks.validate_schema import validate_schema_hook
from engine.schema import load_flow_file, validate_flow
from engine.state import ExecutionState, SQLiteStateStore
from engine.steps.agent_loop import execute_agent_loop
from engine.steps.branch import execute_branch
from engine.steps.checkpoint import execute_checkpoint
from engine.steps.human_gate import HumanGateRequired, execute_human_gate
from engine.steps.llm_call import execute_llm_call
from engine.steps.loop import execute_loop
from engine.steps.noop import execute_noop
from engine.steps.parallel import execute_parallel
from engine.steps.subflow import execute_subflow
from engine.steps.tool_call import execute_tool_call
from engine.steps.transform import execute_transform
from engine.templates.renderer import render_step_input, render_template

logger = logging.getLogger("appleseed_flow.runner")


class FlowRunner:
    """Execute a flow definition step by step with checkpointing."""

    def __init__(
        self,
        store: SQLiteStateStore | None = None,
        db_path: str = "appleseed_flow.db",
        max_step_retries: int = 5,
        subflow_loader: Any | None = None,
    ):
        self.store = store or SQLiteStateStore(db_path)
        self.doom_detector = DoomLoopDetector(max_retries=max_step_retries)
        self.subflow_loader = subflow_loader

    def run(
        self,
        flow_path: str | None = None,
        flow_data: dict[str, Any] | None = None,
        inputs: dict[str, Any] | None = None,
        execution_id: str | None = None,
        _no_budget: bool = False,
    ) -> ExecutionState:
        """Run a flow from start or resume from checkpoint."""
        # Load flow
        if flow_path:
            data = load_flow_file(flow_path)
        elif flow_data:
            data = validate_flow(flow_data)
        else:
            raise ValueError("Either flow_path or flow_data must be provided")

        flow = data["flow"]
        inputs = inputs or {}

        # Store flow file's directory for subflow resolution
        if flow_path:
            self._flow_base_dir = str(Path(flow_path).parent)

        self._no_budget = _no_budget

        persistence = PersistenceManager(
            flow.get("config", {}).get("persistence"),
            flow_id=flow["id"],
        )

        # Resume or create new execution
        if execution_id:
            state = self._resume(execution_id, flow)
        elif resume_execution_id := persistence.detect_resume():
            state = self._resume(resume_execution_id, flow)
        else:
            state = self._create(flow, inputs)
        persistence.bind_execution(state.execution_id)

        # Save flow snapshot
        self.store.save_flow_snapshot(state.execution_id, data)
        if persistence.artifact_policy == "all":
            persistence.save_artifact("flow.json", data)
        persistence.write_status(state)
        persistence.append_ledger(
            {
                "event": "execution_started",
                "status": state.status,
                "current_step_id": state.current_step_id,
            }
        )

        # Validate secrets
        self._check_secrets(flow)

        # Run the execution loop
        return self._execute(flow, state, persistence)

    def resume(self, execution_id: str, flow_path: str) -> ExecutionState:
        """Resume a paused/failed execution."""
        data = load_flow_file(flow_path)
        flow = data["flow"]
        persistence = PersistenceManager(
            flow.get("config", {}).get("persistence"),
            flow_id=flow["id"],
            execution_id=execution_id,
        )
        state = self._resume(execution_id, flow)
        persistence.write_status(state)
        return self._execute(flow, state, persistence)

    # ── Internal ─────────────────────────────────────────────────────

    def _create(self, flow: dict, inputs: dict) -> ExecutionState:
        """Create a new execution."""
        eid = str(uuid.uuid4())[:12]
        steps = flow["steps"]

        state = ExecutionState(
            execution_id=eid,
            flow_id=flow["id"],
            flow_version=flow.get("version", "0"),
            status="running",
            current_step_index=0,
            current_step_id=steps[0]["id"] if steps else "",
            data=dict(inputs),
        )

        # Apply input defaults
        for key, spec in flow.get("inputs", {}).items():
            if key not in state.data and "default" in spec:
                state.data[key] = spec["default"]

        self.store.save_checkpoint(eid, state.to_dict())
        logger.info("Created execution %s for flow %s", eid, flow["id"])
        return state

    def _resume(self, execution_id: str, flow: dict) -> ExecutionState:
        """Resume from checkpoint."""
        checkpoint = self.store.load_checkpoint(execution_id)
        if checkpoint is None:
            raise FlowError(
                error_type=ErrorType.FATAL,
                message=f"No checkpoint found for execution {execution_id}",
            )
        state = ExecutionState.from_dict(checkpoint)
        state.status = "running"
        logger.info(
            "Resumed execution %s at step %s (index %d)",
            execution_id,
            state.current_step_id,
            state.current_step_index,
        )
        return state

    def _check_secrets(self, flow: dict) -> None:
        """Validate that required secrets are available as env vars."""
        import os

        for secret in flow.get("secrets", []):
            if secret.get("required", True) and not os.environ.get(secret["name"]):
                raise FlowError(
                    error_type=ErrorType.FATAL,
                    message=f"Required secret '{secret['name']}' not found in environment",
                )

    def _execute(
        self,
        flow: dict,
        state: ExecutionState,
        persistence: PersistenceManager | None = None,
    ) -> ExecutionState:
        """Main execution loop."""
        steps = flow["steps"]
        step_index = {s["id"]: i for i, s in enumerate(steps)}
        # Store for nested step lookup (loop body references)
        self._step_index_map = {s["id"]: s for s in steps}
        budget = flow.get("config", {}).get("budget", {})
        max_cost = budget.get("max_cost_usd")
        warn_pct = budget.get("warn_at_pct", 80)

        # ── Step budget resolution ───────────────────────────────────
        step_budget_config = flow.get("config", {}).get("step_budget")
        step_budget = None
        if not self._no_budget and step_budget_config:
            step_budget = resolve_step_budget(step_budget_config)
        step_count = 0

        if step_budget and step_budget.optimal_steps > 0:
            logger.info(
                "Step budget active (%s): max %d steps",
                step_budget.strategy,
                step_budget.optimal_steps,
            )
            if step_budget.strategy == "economic":
                logger.info(step_budget.summary())

        try:
            while state.current_step_index < len(steps):
                step = steps[state.current_step_index]
                state.current_step_id = step["id"]
                state.updated_at = time.time()

                # Budget check
                if not self._no_budget and max_cost and state.cost_usd >= max_cost:
                    raise BudgetExceededError(
                        spent=state.cost_usd,
                        limit=max_cost,
                        step_id=step["id"],
                    )
                if max_cost and warn_pct:
                    threshold = max_cost * warn_pct / 100
                    if state.cost_usd >= threshold:
                        logger.warning(
                            "Budget warning: spent $%.4f of $%.2f (%.0f%%)",
                            state.cost_usd,
                            max_cost,
                            (state.cost_usd / max_cost) * 100,
                        )

                # Step budget check (economic / fixed)
                if (
                    step_budget
                    and step_budget.optimal_steps > 0
                    and step_count >= step_budget.optimal_steps
                ):
                    logger.warning(
                        "Step budget exhausted: %d/%d steps (%s strategy)",
                        step_count,
                        step_budget.optimal_steps,
                        step_budget.strategy,
                    )
                    raise FlowError(
                        error_type=ErrorType.FATAL,
                        message=(
                            f"step_budget_exhausted: executed {step_count} of "
                            f"{step_budget.optimal_steps} allowed steps "
                            f"({step_budget.strategy} strategy)"
                        ),
                        step_id=step["id"],
                    )

                # Log pre-step
                pre_entry = log_io_hook(
                    step, "pre", state.data, state.execution_id, flow.get("id", "")
                )
                self.store.append_history(state.execution_id, pre_entry)
                if persistence:
                    persistence.append_ledger(
                        {
                            "event": "step_pre",
                            "step_id": step["id"],
                            "step_index": state.current_step_index,
                            "status": state.status,
                        }
                    )

                # Execute step
                output = self._execute_step(step, state)

                # Doom loop check (for steps that produce text output)
                if step["type"] in ("llm", "tool_call"):
                    doom_loop_hook(self.doom_detector, step["id"], output)

                # Validate output schema
                if step["type"] != "branch":
                    output_dict = output if isinstance(output, dict) else {"result": output}
                    validate_schema_hook(step, output_dict)

                    # Merge output into state
                    state.data.update(output_dict)

                # Log post-step
                post_data = output if isinstance(output, dict) else {"_goto": output}
                post_entry = log_io_hook(
                    step, "post", post_data, state.execution_id, flow.get("id", "")
                )
                self.store.append_history(state.execution_id, post_entry)
                if persistence:
                    persistence.append_ledger(
                        {
                            "event": "step_post",
                            "step_id": step["id"],
                            "step_index": state.current_step_index,
                            "status": state.status,
                            "output": post_data,
                        }
                    )
                    if persistence.artifact_policy == "all":
                        persistence.save_artifact(
                            f"{state.current_step_index:03d}-{step['id']}.json",
                            post_data,
                        )

                # Increment step counter for budget tracking
                step_count += 1

                # Advance
                if step["type"] == "branch":
                    target_id = output
                    if target_id not in step_index:
                        raise FlowError(
                            error_type=ErrorType.FATAL,
                            message=f"Branch target '{target_id}' not found",
                            step_id=step["id"],
                        )
                    state.current_step_index = step_index[target_id]
                elif step["type"] == "loop" and isinstance(output, dict) and "_loop_break" in output:
                    break_target = output["_loop_break"]
                    if break_target in step_index:
                        state.current_step_index = step_index[break_target]
                    else:
                        state.current_step_index += 1
                elif step.get("terminal"):
                    state.current_step_index = len(steps)
                else:
                    state.current_step_index += 1

                # Reset doom detector for this step on success
                self.doom_detector.reset(step["id"])

                # Checkpoint
                if persistence is None or persistence.checkpoint_every_step:
                    self.store.save_checkpoint(state.execution_id, state.to_dict())
                if persistence:
                    persistence.write_status(state)

            state.status = "completed"

        except HumanGateRequired as exc:
            state.status = "paused"
            state.error = str(exc)
            state.error_type = exc.error_type.value
            logger.warning("Flow paused: %s", exc)

        except FlowError as exc:
            state.status = "failed"
            state.error = str(exc)
            state.error_type = exc.error_type.value
            logger.error("Flow failed: %s", exc)

        except Exception as exc:
            state.status = "failed"
            state.error = str(exc)
            state.error_type = ErrorType.FATAL.value
            logger.error("Unexpected error: %s", exc, exc_info=True)

        state.updated_at = time.time()
        self.store.save_checkpoint(state.execution_id, state.to_dict())
        if persistence:
            persistence.write_status(state)
            persistence.append_ledger(
                {
                    "event": "execution_finished",
                    "status": state.status,
                    "current_step_id": state.current_step_id,
                    "error": state.error,
                    "error_type": state.error_type,
                }
            )
            if persistence.artifact_policy == "on_error" and state.status in {"failed", "paused"}:
                persistence.save_artifact(
                    f"error-{state.execution_id}.json",
                    state.to_dict(),
                )
        logger.info(
            "Execution %s finished with status=%s",
            state.execution_id,
            state.status,
        )
        return state

    def _execute_step(
        self, step: dict[str, Any], state: ExecutionState
    ) -> Any:
        """Dispatch a single step to the appropriate handler."""
        step_type = step["type"]

        # Render input templates — except for loop/parallel/agent_loop which manage
        # their own rendering with loop-local variables
        if step_type in ("loop", "parallel", "agent_loop") or step.get("_skip_render"):
            # For agent_loop, render scalar template fields
            if step_type == "agent_loop":
                rendered_step = dict(step)
                for key in ("user_instruction", "max_steps"):
                    if key in rendered_step and isinstance(rendered_step[key], str) and "{{" in rendered_step[key]:
                        rendered_step[key] = render_template(rendered_step[key], state.data)
                step_with_rendered = rendered_step
            # For loop, still render top-level template keys like 'items'
            elif step_type == "loop":
                rendered_step = dict(step)
                for key in ("items", "items_var", "max_iterations", "exit_condition"):
                    if key in rendered_step and isinstance(rendered_step[key], str) and "{{" in rendered_step[key]:
                        rendered_step[key] = render_template(rendered_step[key], state.data)
                step_with_rendered = rendered_step
            else:
                step_with_rendered = step
        else:
            rendered_input = render_step_input(
                step.get("input", {}), state.data
            )
            step_with_rendered = {**step, "input": rendered_input}

        if step_type == "tool_call":
            return execute_tool_call(step_with_rendered, state.data)

        elif step_type == "branch":
            return execute_branch(step_with_rendered, state.data)

        elif step_type == "llm":
            prompt = step.get("prompt_template", "")
            rendered_prompt = render_template(prompt, state.data)
            return execute_llm_call(step_with_rendered, state.data, rendered_prompt)

        elif step_type == "gate":
            return self._execute_gate(step_with_rendered, state)

        elif step_type == "agent_loop":
            return self._execute_agent_loop(step_with_rendered, state)

        elif step_type == "human":
            raise HumanGateRequired(
                message=step.get("message", f"Human input required at step '{step['id']}'"),
                step_id=step["id"],
            )

        elif step_type == "human_gate":
            return execute_human_gate(step_with_rendered, state.data)

        elif step_type == "checkpoint":
            return execute_checkpoint(step_with_rendered, state, self.store)

        elif step_type == "transform":
            return execute_transform(step_with_rendered, state.data)

        elif step_type == "noop":
            return execute_noop(step_with_rendered, state.data)

        elif step_type == "parallel":
            return asyncio.run(
                execute_parallel(
                    step_with_rendered,
                    state.data,
                    self._execute_nested_step,
                )
            )

        elif step_type == "loop":
            return execute_loop(
                step_with_rendered,
                state.data,
                self._execute_nested_step,
            )

        elif step_type == "subflow":
            return execute_subflow(
                step_with_rendered,
                state.data,
                self._run_subflow,
                loader=self.subflow_loader,
                base_dir=getattr(self, "_flow_base_dir", "."),
            )

        else:
            raise FlowError(
                error_type=ErrorType.FATAL,
                message=f"Unknown step type: '{step_type}'",
                step_id=step.get("id"),
            )

    def _execute_gate(
        self, step: dict[str, Any], state: ExecutionState
    ) -> dict[str, Any]:
        """Execute a gate (validation) step."""
        from engine.steps.branch import _safe_eval

        condition = step.get("condition", "True")
        try:
            result = _safe_eval(condition, state.data)
        except Exception as exc:
            raise FlowError(
                error_type=ErrorType.SCHEMA_VIOLATION,
                message=f"Gate condition eval failed: {exc}",
                step_id=step.get("id"),
            ) from exc

        if not result:
            raise FlowError(
                error_type=ErrorType.SCHEMA_VIOLATION,
                message=f"Gate '{step.get('id')}' failed: {condition}",
                step_id=step.get("id"),
                retryable=True,
            )

        return {"gate_passed": True}

    def _execute_agent_loop(
        self, step: dict[str, Any], state: ExecutionState
    ) -> dict[str, Any]:
        """Execute an agent_loop step — LLM-driven tool selection.

        Injects the LLM adapter and tool executor into the step dict,
        then delegates to execute_agent_loop.
        """
        from engine.steps.llm_call import get_llm_adapter
        from engine.tools.registry import get_tool

        # Inject LLM adapter
        llm_adapter = get_llm_adapter()
        if llm_adapter is None:
            raise FlowError(
                error_type=ErrorType.FATAL,
                message="agent_loop requires an LLM adapter. Call set_llm_adapter() first.",
                step_id=step.get("id"),
            )

        def llm_fn(prompt: str) -> str:
            return llm_adapter(prompt)

        # Inject tool executor
        def tool_executor(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
            tool_fn = get_tool(tool_name)
            if tool_fn is None:
                return {"success": False, "error": f"Tool '{tool_name}' not found"}
            return tool_fn(args)

        # Inject callables into the step (not serializable, but used at runtime)
        step_with_fns = {**step, "_llm_fn": llm_fn, "_tool_executor": tool_executor}

        return execute_agent_loop(step_with_fns, state.data)

    def _execute_nested_step(
        self,
        step: dict[str, Any],
        state_data: dict[str, Any],
    ) -> dict[str, Any]:
        # If this is a body step reference (has _ref), look up the actual
        # step definition from the flow's step list
        ref_id = step.get("_ref")
        if ref_id and hasattr(self, "_step_index_map"):
            actual_step = self._step_index_map.get(ref_id)
            if actual_step:
                step = {**actual_step}

        # Build nested state that merges loop-local variables with global state
        merged_data = dict(getattr(self, "_global_state_data", {}) or {})
        merged_data.update(state_data)

        nested_state = ExecutionState(
            execution_id="nested",
            flow_id="nested",
            flow_version="0",
            status="running",
            current_step_id=step.get("id", "nested"),
            data=merged_data,
        )

        # Render input with merged state (includes loop_index etc.)
        rendered_input = render_step_input(step.get("input", {}), merged_data)
        step = {**step, "input": rendered_input, "_skip_render": True}

        result = self._execute_step(step, nested_state)
        return result if isinstance(result, dict) else {"result": result}

    def _run_subflow(
        self,
        flow_ref: dict[str, Any],
        state_data: dict[str, Any],
    ) -> dict[str, Any]:
        # Save runner state that may be overwritten by re-entrant run()
        saved_step_index_map = getattr(self, "_step_index_map", None)
        saved_flow_base_dir = getattr(self, "_flow_base_dir", None)
        try:
            if "flow_path" in flow_ref:
                result = self.run(flow_path=flow_ref["flow_path"], inputs=dict(state_data))
            else:
                flow_data = flow_ref.get("flow", flow_ref)
                if "flow" not in flow_data:
                    flow_data = {"flow": flow_data}
                result = self.run(flow_data=flow_data, inputs=dict(state_data))
        finally:
            # Restore parent flow's state
            if saved_step_index_map is not None:
                self._step_index_map = saved_step_index_map
            if saved_flow_base_dir is not None:
                self._flow_base_dir = saved_flow_base_dir

        if result.status != "completed":
            raise FlowError(
                error_type=ErrorType.FATAL,
                message=f"Subflow failed: {result.error or result.status}",
                step_id=result.current_step_id,
                detail={"execution_id": result.execution_id, "error_type": result.error_type},
            )

        return result.data

    def close(self) -> None:
        """Close the state store."""
        self.store.close()

    def __enter__(self) -> "FlowRunner":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

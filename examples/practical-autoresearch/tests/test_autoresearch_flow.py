"""Tests for the autoresearch flow YAML definitions.

Validates schema compliance, step completeness, loop structure, subflow
references, and methodology coverage against the Appleseed Flow engine schema.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

# ── Locate flow files relative to this test ───────────────────────────

EXAMPLE_DIR = Path(__file__).resolve().parent.parent
MAIN_FLOW = EXAMPLE_DIR / "autoresearch-loop.yaml"
TELESCOPE_FLOW = EXAMPLE_DIR / "autoresearch-telescope.yaml"
ROUND_TEMPLATE = EXAMPLE_DIR / "autoresearch-round-template.yaml"

# Try to import the engine schema validator; fall back to pure-YAML checks
# if the engine is not on sys.path (e.g. running tests from the example dir).
try:
    # When running from repo root: python -m pytest examples/
    from engine.schema import validate_flow, FlowValidationError

    HAS_ENGINE = True
except ImportError:
    HAS_ENGINE = False


# ── Helpers ───────────────────────────────────────────────────────────


def _load_yaml(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def _step_ids(data: dict) -> list[str]:
    return [s["id"] for s in data["flow"]["steps"]]


def _step_types(data: dict) -> list[str]:
    return [s["type"] for s in data["flow"]["steps"]]


def _steps_by_type(data: dict, step_type: str) -> list[dict]:
    return [s for s in data["flow"]["steps"] if s["type"] == step_type]


# ── File existence ────────────────────────────────────────────────────


class TestFileExistence:
    def test_main_flow_exists(self):
        assert MAIN_FLOW.is_file(), f"Missing: {MAIN_FLOW}"

    def test_telescope_flow_exists(self):
        assert TELESCOPE_FLOW.is_file(), f"Missing: {TELESCOPE_FLOW}"

    def test_round_template_exists(self):
        assert ROUND_TEMPLATE.is_file(), f"Missing: {ROUND_TEMPLATE}"

    def test_readme_exists(self):
        assert (EXAMPLE_DIR / "README.md").is_file(), "Missing: README.md"


# ── YAML parse ────────────────────────────────────────────────────────


class TestYAMLParse:
    @pytest.fixture(params=["main", "telescope", "round"])
    def flow_data(self, request):
        mapping = {
            "main": MAIN_FLOW,
            "telescope": TELESCOPE_FLOW,
            "round": ROUND_TEMPLATE,
        }
        return _load_yaml(mapping[request.param])

    def test_valid_yaml(self, flow_data):
        assert isinstance(flow_data, dict)

    def test_has_flow_key(self, flow_data):
        assert "flow" in flow_data

    def test_has_id(self, flow_data):
        assert "id" in flow_data["flow"]

    def test_has_version(self, flow_data):
        assert "version" in flow_data["flow"]

    def test_has_steps(self, flow_data):
        assert "steps" in flow_data["flow"]
        assert len(flow_data["flow"]["steps"]) > 0

    def test_all_steps_have_required_fields(self, flow_data):
        for step in flow_data["flow"]["steps"]:
            assert "id" in step, f"Step missing 'id': {step.get('name', '?')}"
            assert "name" in step, f"Step missing 'name': {step['id']}"
            assert "type" in step, f"Step missing 'type': {step['id']}"


# ── Engine schema validation (when available) ─────────────────────────


@pytest.mark.skipif(not HAS_ENGINE, reason="engine.schema not importable")
class TestEngineSchemaValidation:
    def test_main_flow_validates(self):
        data = _load_yaml(MAIN_FLOW)
        result = validate_flow(data)
        assert result["flow"]["id"] == "autoresearch-loop"

    def test_telescope_flow_validates(self):
        data = _load_yaml(TELESCOPE_FLOW)
        result = validate_flow(data)
        assert result["flow"]["id"] == "autoresearch-telescope"

    def test_round_template_validates(self):
        data = _load_yaml(ROUND_TEMPLATE)
        result = validate_flow(data)
        assert result["flow"]["id"] == "autoresearch-round-template"


# ── Main flow structure ───────────────────────────────────────────────


class TestMainFlowStructure:
    @pytest.fixture
    def flow(self):
        return _load_yaml(MAIN_FLOW)

    def test_flow_id(self, flow):
        assert flow["flow"]["id"] == "autoresearch-loop"

    def test_has_inputs(self, flow):
        inputs = flow["flow"]["inputs"]
        required_inputs = [
            "research_question",
            "project_dir",
            "max_rounds",
            "target_metric_threshold",
            "eval_command",
        ]
        for name in required_inputs:
            assert name in inputs, f"Missing input: {name}"

    def test_has_config_budget(self, flow):
        assert "config" in flow["flow"]
        assert "budget" in flow["flow"]["config"]

    # ── Phase 1: Setup steps ──────────────────────────────────────────

    def test_setup_workspace_step(self, flow):
        ids = _step_ids(flow)
        assert "setup_workspace" in ids

    def test_read_program_step(self, flow):
        ids = _step_ids(flow)
        assert "read_program" in ids

    # ── Phase 2: Baseline ─────────────────────────────────────────────

    def test_verify_baseline_step(self, flow):
        ids = _step_ids(flow)
        assert "verify_baseline" in ids

    def test_baseline_gate_step(self, flow):
        ids = _step_ids(flow)
        assert "baseline_gate" in ids

    def test_baseline_gate_has_conditions(self, flow):
        gate = [s for s in flow["flow"]["steps"] if s["id"] == "baseline_gate"][0]
        assert gate["type"] == "branch"
        assert len(gate["conditions"]) >= 2

    # ── Phase 3: Experiment loop ──────────────────────────────────────

    def test_experiment_loop_step(self, flow):
        ids = _step_ids(flow)
        assert "experiment_loop" in ids
        loop = [s for s in flow["flow"]["steps"] if s["id"] == "experiment_loop"][0]
        assert loop["type"] == "loop"

    def test_loop_has_items(self, flow):
        loop = [s for s in flow["flow"]["steps"] if s["id"] == "experiment_loop"][0]
        assert "items" in loop

    def test_loop_has_iterator(self, flow):
        loop = [s for s in flow["flow"]["steps"] if s["id"] == "experiment_loop"][0]
        assert "iterator" in loop

    def test_loop_has_body(self, flow):
        loop = [s for s in flow["flow"]["steps"] if s["id"] == "experiment_loop"][0]
        assert "body" in loop
        assert "steps" in loop["body"]

    # ── Round steps within the loop ───────────────────────────────────

    def test_read_status_step(self, flow):
        assert "read_status" in _step_ids(flow)

    def test_select_hypothesis_step(self, flow):
        ids = _step_ids(flow)
        assert "select_hypothesis" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "select_hypothesis"][0]
        assert step["type"] == "llm"
        assert "prompt_template" in step

    def test_human_review_hypothesis_step(self, flow):
        ids = _step_ids(flow)
        assert "human_review_hypothesis" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "human_review_hypothesis"][0]
        assert step["type"] == "human_gate"

    def test_execute_experiment_subflow(self, flow):
        ids = _step_ids(flow)
        assert "execute_experiment" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "execute_experiment"][0]
        assert step["type"] == "subflow"
        assert "flow_id" in step

    def test_deep_analysis_step(self, flow):
        ids = _step_ids(flow)
        assert "deep_analysis" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "deep_analysis"][0]
        assert step["type"] == "llm"
        # Verify 5-question analysis is in the prompt
        prompt = step["prompt_template"]
        assert "primary metric improve" in prompt.lower() or "metric improve" in prompt.lower()
        assert "slices" in prompt.lower()
        assert "failure distribution" in prompt.lower()
        assert "signal" in prompt.lower()
        assert "next move" in prompt.lower() or "best next" in prompt.lower()

    def test_acceptance_gate_step(self, flow):
        ids = _step_ids(flow)
        assert "acceptance_gate" in ids
        gate = [s for s in flow["flow"]["steps"] if s["id"] == "acceptance_gate"][0]
        assert gate["type"] == "branch"
        # Must have ACCEPT, REJECT, EXPLORE paths
        gotos = {c["goto"] for c in gate["conditions"]}
        assert "apply_accept" in gotos
        assert "apply_reject" in gotos
        assert "apply_explore" in gotos

    def test_write_round_log_step(self, flow):
        assert "write_round_log" in _step_ids(flow)

    def test_update_status_step(self, flow):
        assert "update_status" in _step_ids(flow)

    def test_sota_scan_step(self, flow):
        ids = _step_ids(flow)
        assert "sota_scan" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "sota_scan"][0]
        assert step["type"] == "llm"

    def test_check_stop_condition_step(self, flow):
        ids = _step_ids(flow)
        assert "check_stop_condition" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "check_stop_condition"][0]
        assert step["type"] == "branch"

    # ── Phase 4: Final report ─────────────────────────────────────────

    def test_final_report_step(self, flow):
        ids = _step_ids(flow)
        assert "final_report" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "final_report"][0]
        assert step["type"] == "llm"
        assert step.get("terminal") is True

    # ── No duplicate step ids ─────────────────────────────────────────

    def test_no_duplicate_step_ids(self, flow):
        ids = _step_ids(flow)
        assert len(ids) == len(set(ids)), f"Duplicate step ids: {[x for x in ids if ids.count(x) > 1]}"

    # ── Error handling ────────────────────────────────────────────────

    def test_has_global_error_handler(self, flow):
        assert "on_error" in flow["flow"]


# ── Telescope subflow structure ───────────────────────────────────────


class TestTelescopeFlowStructure:
    @pytest.fixture
    def flow(self):
        return _load_yaml(TELESCOPE_FLOW)

    def test_flow_id(self, flow):
        assert flow["flow"]["id"] == "autoresearch-telescope"

    def test_has_inputs(self, flow):
        inputs = flow["flow"]["inputs"]
        for name in ["project_dir", "eval_command", "hypothesis", "baseline_score"]:
            assert name in inputs, f"Missing input: {name}"

    def test_coarse_sweep_step(self, flow):
        assert "coarse_sweep" in _step_ids(flow)

    def test_coarse_analysis_step(self, flow):
        assert "coarse_analysis" in _step_ids(flow)
        step = [s for s in flow["flow"]["steps"] if s["id"] == "coarse_analysis"][0]
        assert step["type"] == "llm"

    def test_fine_tune_gate(self, flow):
        assert "fine_tune_gate" in _step_ids(flow)

    def test_fine_tune_step(self, flow):
        assert "fine_tune" in _step_ids(flow)

    def test_scale_gate(self, flow):
        assert "scale_gate" in _step_ids(flow)

    def test_scale_run_step(self, flow):
        assert "scale_run" in _step_ids(flow)

    def test_telescope_summary_step(self, flow):
        ids = _step_ids(flow)
        assert "telescope_summary" in ids
        step = [s for s in flow["flow"]["steps"] if s["id"] == "telescope_summary"][0]
        assert step.get("terminal") is True

    def test_three_phase_structure(self, flow):
        """Verify the telescope has all three phases: coarse, fine, scale."""
        ids = _step_ids(flow)
        assert "coarse_sweep" in ids
        assert "fine_tune" in ids
        assert "scale_run" in ids

    def test_gates_allow_early_exit(self, flow):
        """Fine-tune gate and scale gate can skip to summary."""
        for gate_id in ["fine_tune_gate", "scale_gate"]:
            gate = [s for s in flow["flow"]["steps"] if s["id"] == gate_id][0]
            gotos = {c["goto"] for c in gate["conditions"]}
            assert "telescope_summary" in gotos, f"{gate_id} must allow skip to summary"

    def test_no_duplicate_step_ids(self, flow):
        ids = _step_ids(flow)
        assert len(ids) == len(set(ids))


# ── Round template structure ──────────────────────────────────────────


class TestRoundTemplateStructure:
    @pytest.fixture
    def flow(self):
        return _load_yaml(ROUND_TEMPLATE)

    def test_flow_id(self, flow):
        assert flow["flow"]["id"] == "autoresearch-round-template"

    def test_has_inputs(self, flow):
        inputs = flow["flow"]["inputs"]
        for name in ["project_dir", "round_number", "eval_command", "research_question"]:
            assert name in inputs, f"Missing input: {name}"

    def test_has_core_round_steps(self, flow):
        ids = _step_ids(flow)
        expected = [
            "read_status",
            "select_hypothesis",
            "execute_experiment",
            "deep_analysis",
            "acceptance_gate",
            "write_round_log",
            "update_status",
            "sota_scan",
        ]
        for step_id in expected:
            assert step_id in ids, f"Missing step: {step_id}"

    def test_acceptance_gate_has_three_outcomes(self, flow):
        gate = [s for s in flow["flow"]["steps"] if s["id"] == "acceptance_gate"][0]
        gotos = {c["goto"] for c in gate["conditions"]}
        assert len(gotos) == 3, f"Expected 3 outcomes, got: {gotos}"

    def test_no_duplicate_step_ids(self, flow):
        ids = _step_ids(flow)
        assert len(ids) == len(set(ids))


# ── Methodology coverage ──────────────────────────────────────────────


class TestMethodologyCoverage:
    """Verify that all major methodology sections are represented in the flows."""

    @pytest.fixture
    def main(self):
        return _load_yaml(MAIN_FLOW)

    @pytest.fixture
    def telescope(self):
        return _load_yaml(TELESCOPE_FLOW)

    def test_section_1_baseline_trustworthy(self, main):
        """§1 — baseline must be trustworthy."""
        ids = _step_ids(main)
        assert "verify_baseline" in ids
        assert "baseline_gate" in ids

    def test_section_2_telescope_method(self, telescope):
        """§2 — coarse → fine-tune → scale."""
        ids = _step_ids(telescope)
        assert "coarse_sweep" in ids
        assert "fine_tune" in ids
        assert "scale_run" in ids

    def test_section_3_direction_over_results(self, main):
        """§3 — referenced in hypothesis selection prompt."""
        step = [s for s in main["flow"]["steps"] if s["id"] == "select_hypothesis"][0]
        assert "direction" in step["prompt_template"].lower()

    def test_section_4_five_question_analysis(self, main):
        """§4 — every round must end in analysis."""
        step = [s for s in main["flow"]["steps"] if s["id"] == "deep_analysis"][0]
        prompt = step["prompt_template"]
        assert "five questions" in prompt.lower() or "5" in prompt

    def test_section_5_keep_changes_attributable(self, main):
        """§5 — one hypothesis per round."""
        step = [s for s in main["flow"]["steps"] if s["id"] == "select_hypothesis"][0]
        assert "one hypothesis" in step["prompt_template"].lower()

    def test_section_8_small_sample_warning(self, main):
        """§8 — n<30 category conclusions are unreliable."""
        step = [s for s in main["flow"]["steps"] if s["id"] == "deep_analysis"][0]
        prompt = step["prompt_template"]
        assert "n < 30" in prompt or "n<30" in prompt or "30" in prompt

    def test_section_9_sota_scanning(self, main):
        """§9 — continuous SOTA scanning, controlled adoption."""
        assert "sota_scan" in _step_ids(main)
        step = [s for s in main["flow"]["steps"] if s["id"] == "sota_scan"][0]
        assert "controlled" in step["prompt_template"].lower()

    def test_section_11_durable_files(self, main):
        """§11 — durable files beat transient session memory."""
        ids = _step_ids(main)
        assert "write_round_log" in ids
        assert "update_status" in ids

    def test_section_12_stop_conditions(self, main):
        """§12 — plateau protocol, stop conditions."""
        assert "check_stop_condition" in _step_ids(main)

    def test_section_17_experiment_directory(self, main):
        """§17 — experiment directory structure."""
        step = [s for s in main["flow"]["steps"] if s["id"] == "write_round_log"][0]
        assert "experiments/" in str(step.get("input", {}))

    def test_section_19_failure_sampling_referenced(self, main):
        """§19 — failure case sampling referenced in analysis."""
        step = [s for s in main["flow"]["steps"] if s["id"] == "deep_analysis"][0]
        prompt = step["prompt_template"]
        assert "failure" in prompt.lower()

    def test_section_20_acceptance_gate(self, main):
        """§20 — acceptance gate with ACCEPT/REJECT/EXPLORE."""
        gate = [s for s in main["flow"]["steps"] if s["id"] == "acceptance_gate"][0]
        gotos = {c["goto"] for c in gate["conditions"]}
        assert "apply_accept" in gotos
        assert "apply_reject" in gotos
        assert "apply_explore" in gotos


# ── Cross-flow consistency ────────────────────────────────────────────


class TestCrossFlowConsistency:
    """Verify that the main flow and subflows are consistent."""

    def test_main_references_telescope(self):
        main = _load_yaml(MAIN_FLOW)
        step = [s for s in main["flow"]["steps"] if s["id"] == "execute_experiment"][0]
        assert step["flow_id"] == "autoresearch-telescope.yaml"

    def test_telescope_file_exists_at_referenced_path(self):
        """The subflow file referenced by the main flow must exist."""
        assert TELESCOPE_FLOW.is_file()

    def test_round_template_references_telescope(self):
        rnd = _load_yaml(ROUND_TEMPLATE)
        step = [s for s in rnd["flow"]["steps"] if s["id"] == "execute_experiment"][0]
        assert step["flow_id"] == "autoresearch-telescope.yaml"

    def test_step_types_are_valid(self):
        valid_types = {
            "llm", "tool_call", "human", "gate", "branch", "subflow",
            "loop", "parallel", "human_gate", "checkpoint", "transform", "noop",
        }
        for path in [MAIN_FLOW, TELESCOPE_FLOW, ROUND_TEMPLATE]:
            data = _load_yaml(path)
            for step in data["flow"]["steps"]:
                assert step["type"] in valid_types, (
                    f"{path.name} step '{step['id']}' has invalid type: {step['type']}"
                )

    def test_tool_call_steps_have_tool(self):
        for path in [MAIN_FLOW, TELESCOPE_FLOW, ROUND_TEMPLATE]:
            data = _load_yaml(path)
            for step in data["flow"]["steps"]:
                if step["type"] == "tool_call":
                    assert "tool" in step, (
                        f"{path.name} step '{step['id']}' is tool_call but missing 'tool'"
                    )

    def test_llm_steps_have_prompt_template(self):
        for path in [MAIN_FLOW, TELESCOPE_FLOW, ROUND_TEMPLATE]:
            data = _load_yaml(path)
            for step in data["flow"]["steps"]:
                if step["type"] == "llm":
                    assert "prompt_template" in step, (
                        f"{path.name} step '{step['id']}' is llm but missing 'prompt_template'"
                    )

    def test_branch_steps_have_conditions(self):
        for path in [MAIN_FLOW, TELESCOPE_FLOW, ROUND_TEMPLATE]:
            data = _load_yaml(path)
            for step in data["flow"]["steps"]:
                if step["type"] == "branch":
                    assert "conditions" in step, (
                        f"{path.name} step '{step['id']}' is branch but missing 'conditions'"
                    )
                    assert len(step["conditions"]) >= 2, (
                        f"{path.name} step '{step['id']}' branch needs at least 2 conditions"
                    )

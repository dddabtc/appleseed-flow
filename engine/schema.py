"""YAML flow schema definition and validation via jsonschema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import yaml

# ── JSON Schema for Appleseed Flow YAML DSL ──────────────────────────────

FLOW_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Appleseed Flow Definition",
    "type": "object",
    "required": ["flow"],
    "additionalProperties": False,
    "properties": {
        "flow": {
            "type": "object",
            "required": ["id", "version", "steps"],
            "additionalProperties": False,
            "properties": {
                "id": {
                    "type": "string",
                    "pattern": "^[a-z0-9][a-z0-9_-]*$",
                    "description": "Unique flow identifier (kebab-case)",
                },
                "version": {"type": "string"},
                "description": {"type": "string"},
                "config": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "budget": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "max_cost_usd": {"type": "number", "minimum": 0},
                                "warn_at_pct": {
                                    "type": "integer",
                                    "minimum": 0,
                                    "maximum": 100,
                                    "default": 80,
                                },
                                "track_by": {
                                    "type": "array",
                                    "items": {
                                        "type": "string",
                                        "enum": ["flow", "step", "model"],
                                    },
                                },
                            },
                        },
                        "step_budget": {
                            "type": "object",
                            "properties": {
                                "strategy": {
                                    "type": "string",
                                    "enum": ["fixed", "economic", "unlimited"],
                                    "default": "fixed",
                                },
                                "max_steps": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "description": "For fixed strategy: explicit step limit.",
                                },
                                "max_cost_per_case_usd": {
                                    "type": "number",
                                    "minimum": 0,
                                    "description": "For economic strategy: max compute budget per case.",
                                },
                                "error_cost_usd": {
                                    "type": "number",
                                    "minimum": 0,
                                    "description": "Estimated cost of a single case failure (for economic calc).",
                                },
                                "model_cost": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "properties": {
                                        "input_per_m_tokens": {"type": "number", "minimum": 0},
                                        "output_per_m_tokens": {"type": "number", "minimum": 0},
                                        "cache_read_per_m_tokens": {"type": "number", "minimum": 0},
                                        "cache_hit_rate": {
                                            "type": "number",
                                            "minimum": 0,
                                            "maximum": 1,
                                        },
                                    },
                                },
                                "avg_tokens_per_step": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "properties": {
                                        "input_new": {"type": "integer", "minimum": 1},
                                        "input_cached": {"type": "integer", "minimum": 0},
                                        "output": {"type": "integer", "minimum": 1},
                                    },
                                },
                                "dynamic": {
                                    "type": "boolean",
                                    "default": False,
                                    "description": "Adjust per-case budget based on estimated complexity.",
                                },
                                "num_cases": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "description": "Number of cases in the batch (for total cost calculation).",
                                },
                                "max_rate": {
                                    "type": "number",
                                    "minimum": 0,
                                    "maximum": 1,
                                    "description": "Pass rate ceiling (default 0.92).",
                                },
                                "clamp_min": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "description": "Minimum steps regardless of economics.",
                                },
                                "clamp_max": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "description": "Maximum steps regardless of economics.",
                                },
                            },
                            "required": ["strategy"],
                        },
                        "persistence": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "root_dir": {"type": "string"},
                                "ledger_file": {"type": "string"},
                                "status_file": {"type": "string"},
                                "checkpoint_every_step": {"type": "boolean"},
                                "resume": {"type": "boolean"},
                                "artifact_policy": {
                                    "type": "string",
                                    "enum": ["none", "on_error", "all"],
                                },
                            },
                        },
                    },
                },
                "secrets": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["name"],
                        "additionalProperties": False,
                        "properties": {
                            "name": {"type": "string"},
                            "required": {"type": "boolean", "default": True},
                            "description": {"type": "string"},
                        },
                    },
                },
                "inputs": {
                    "type": "object",
                    "additionalProperties": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string"},
                            "required": {"type": "boolean"},
                            "default": {},
                            "enum": {"type": "array"},
                        },
                    },
                },
                "steps": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"$ref": "#/$defs/step"},
                },
                "on_error": {
                    "$ref": "#/$defs/error_handler",
                },
            },
        },
    },
    "$defs": {
        "error_action": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["retry", "pause_and_notify", "fail", "skip"],
                },
                "max": {"type": "integer", "minimum": 1},
                "backoff": {
                    "type": "string",
                    "enum": ["exponential", "fixed", "linear"],
                },
                "delay_seconds": {"type": "number", "minimum": 0},
                "feedback": {"type": "boolean"},
                "message": {"type": "string"},
            },
        },
        "error_handler": {
            "type": "object",
            "properties": {
                "default": {
                    "oneOf": [
                        {"type": "string"},
                        {"$ref": "#/$defs/error_action"},
                    ]
                },
                "transient": {"$ref": "#/$defs/error_action"},
                "auth_failure": {"$ref": "#/$defs/error_action"},
                "rate_limit": {"$ref": "#/$defs/error_action"},
                "schema_violation": {"$ref": "#/$defs/error_action"},
                "fatal": {"$ref": "#/$defs/error_action"},
                "max_retries": {"type": "integer", "minimum": 0},
            },
        },
        "branch_condition": {
            "type": "object",
            "properties": {
                "if": {"type": "string"},
                "else": {},
                "goto": {"type": "string"},
            },
            "required": ["goto"],
        },
        "step": {
            "type": "object",
            "required": ["id", "name", "type"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-z0-9_]+$"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "type": {
                    "type": "string",
                    "enum": [
                        "llm",
                        "tool_call",
                        "human",
                        "gate",
                        "branch",
                        "subflow",
                        "loop",
                        "parallel",
                        "human_gate",
                        "checkpoint",
                        "transform",
                        "noop",
                        "agent_loop",
                    ],
                },
                "tool": {"type": "string"},
                "prompt_template": {"type": "string"},
                "input": {"type": "object"},
                "items": {},
                "iterator": {"type": "string"},
                "body": {"type": "object"},
                "branches": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "result_key": {"type": "string"},
                "flow": {"type": "object"},
                "flow_path": {"type": "string"},
                "label": {"type": "string"},
                "output": {
                    "type": "object",
                    "additionalProperties": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string"},
                            "enum": {"type": "array"},
                        },
                    },
                },
                "condition": {"type": "string"},
                "conditions": {
                    "type": "array",
                    "items": {"$ref": "#/$defs/branch_condition"},
                },
                "on_fail": {"type": "string"},
                "on_error": {"$ref": "#/$defs/error_handler"},
                "terminal": {"type": "boolean"},
                "flow_id": {"type": "string"},
                "error_propagation": {
                    "type": "string",
                    "enum": ["full", "summary", "opaque"],
                },
            },
        },
    },
}


class FlowValidationError(Exception):
    """Raised when a flow YAML fails schema validation."""

    def __init__(self, message: str, errors: list[str] | None = None):
        super().__init__(message)
        self.errors = errors or []


def validate_flow(data: dict[str, Any]) -> dict[str, Any]:
    """Validate a parsed flow dict against the schema.

    Returns the flow dict on success, raises FlowValidationError on failure.
    """
    try:
        jsonschema.validate(instance=data, schema=FLOW_SCHEMA)
    except jsonschema.ValidationError as exc:
        path = " → ".join(str(p) for p in exc.absolute_path) if exc.absolute_path else "(root)"
        raise FlowValidationError(
            f"Schema validation failed at {path}: {exc.message}",
            errors=[exc.message],
        ) from exc

    # Semantic checks beyond what jsonschema handles
    flow = data["flow"]
    step_ids = {s["id"] for s in flow["steps"]}
    errors: list[str] = []

    for step in flow["steps"]:
        # Branch targets must reference existing step ids
        if step["type"] == "branch":
            for cond in step.get("conditions", []):
                target = cond.get("goto")
                if target and target not in step_ids:
                    errors.append(
                        f"Step '{step['id']}': branch target '{target}' "
                        f"does not match any step id"
                    )

        # tool_call must have tool field
        if step["type"] == "tool_call" and "tool" not in step:
            errors.append(f"Step '{step['id']}': tool_call step must have 'tool' field")

        # llm must have prompt_template
        if step["type"] == "llm" and "prompt_template" not in step:
            errors.append(
                f"Step '{step['id']}': llm step must have 'prompt_template' field"
            )

        if step["type"] == "loop":
            if "body" not in step:
                errors.append(f"Step '{step['id']}': loop step must have 'body' field")
            if "iterator" not in step:
                errors.append(f"Step '{step['id']}': loop step must have 'iterator' field")
            if "items" not in step:
                errors.append(f"Step '{step['id']}': loop step must have 'items' field")

        if step["type"] == "parallel" and not step.get("branches"):
            errors.append(f"Step '{step['id']}': parallel step must have non-empty 'branches'")

        if step["type"] == "subflow":
            if not any(key in step for key in ("flow", "flow_path", "flow_id")):
                errors.append(
                    f"Step '{step['id']}': subflow step must define one of "
                    "'flow', 'flow_path', or 'flow_id'"
                )

    # Duplicate step ids
    seen: set[str] = set()
    for step in flow["steps"]:
        if step["id"] in seen:
            errors.append(f"Duplicate step id: '{step['id']}'")
        seen.add(step["id"])

    if errors:
        detail = "; ".join(errors)
        raise FlowValidationError(
            f"Flow validation failed: {detail}",
            errors=errors,
        )

    return data


def load_flow_file(path: str | Path) -> dict[str, Any]:
    """Load and validate a YAML flow file. Returns the parsed dict."""
    path = Path(path)
    with open(path) as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise FlowValidationError(f"Flow file must be a YAML mapping, got {type(data).__name__}")
    return validate_flow(data)


def get_schema_json() -> str:
    """Return the JSON schema as a formatted JSON string."""
    return json.dumps(FLOW_SCHEMA, indent=2)

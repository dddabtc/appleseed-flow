"""Jinja2-based template rendering for Appleseed Flow.

Renders step inputs and prompt templates against execution state.
Templates use ``{{variable}}`` syntax (Jinja2 default).
"""

from __future__ import annotations

from typing import Any

from jinja2 import BaseLoader, Environment, StrictUndefined, TemplateSyntaxError


# Sandboxed Jinja2 environment — no file system access
# Use StrictUndefined so missing variables raise errors rather than silently
# rendering as empty strings.
_env = Environment(
    loader=BaseLoader(),
    undefined=StrictUndefined,
    autoescape=False,
    keep_trailing_newline=True,
)


def render_template(template_str: str, variables: dict[str, Any]) -> str:
    """Render a Jinja2 template string with the given variables.

    Raises ValueError on undefined variables or syntax errors.
    """
    try:
        tmpl = _env.from_string(template_str)
        return tmpl.render(**variables)
    except TemplateSyntaxError as exc:
        raise ValueError(f"Template syntax error: {exc}") from exc
    except Exception as exc:
        raise ValueError(f"Template render error: {exc}") from exc


def render_step_input(
    step_input: dict[str, Any],
    state_data: dict[str, Any],
) -> dict[str, Any]:
    """Render all string values in a step's input dict.

    Non-string values are passed through unchanged.
    Nested dicts are rendered recursively.
    """
    return _render_recursive(step_input, state_data)


def _render_recursive(obj: Any, variables: dict[str, Any]) -> Any:
    """Recursively render Jinja2 templates in nested structures."""
    if isinstance(obj, str):
        # Only render if it contains template syntax
        if "{{" in obj or "{%" in obj:
            return render_template(obj, variables)
        return obj
    if isinstance(obj, dict):
        return {k: _render_recursive(v, variables) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_render_recursive(item, variables) for item in obj]
    return obj

"""Tests for Jinja2 template rendering."""

import pytest

from engine.templates.renderer import render_step_input, render_template


class TestRenderTemplate:
    def test_simple_substitution(self):
        assert render_template("Hello {{name}}", {"name": "World"}) == "Hello World"

    def test_multiple_vars(self):
        result = render_template(
            "{{method}} {{url}} timeout={{timeout}}",
            {"method": "GET", "url": "https://example.com", "timeout": 10},
        )
        assert result == "GET https://example.com timeout=10"

    def test_undefined_var_raises(self):
        with pytest.raises(ValueError, match="render error"):
            render_template("{{missing}}", {})

    def test_plain_string_passthrough(self):
        assert render_template("no templates here", {}) == "no templates here"

    def test_conditional(self):
        tmpl = "{% if urgent %}URGENT: {% endif %}{{message}}"
        assert render_template(tmpl, {"urgent": True, "message": "hi"}) == "URGENT: hi"
        assert render_template(tmpl, {"urgent": False, "message": "hi"}) == "hi"


class TestRenderStepInput:
    def test_render_dict_values(self):
        step_input = {
            "url": "{{base_url}}/health",
            "method": "GET",
            "timeout": 10,
        }
        state = {"base_url": "https://example.com"}
        result = render_step_input(step_input, state)
        assert result["url"] == "https://example.com/health"
        assert result["method"] == "GET"
        assert result["timeout"] == 10

    def test_nested_dict(self):
        step_input = {
            "headers": {
                "Authorization": "Bearer {{token}}",
                "Content-Type": "application/json",
            }
        }
        result = render_step_input(step_input, {"token": "abc123"})
        assert result["headers"]["Authorization"] == "Bearer abc123"

    def test_list_rendering(self):
        step_input = {"tags": ["{{env}}", "health-check"]}
        result = render_step_input(step_input, {"env": "prod"})
        assert result["tags"] == ["prod", "health-check"]

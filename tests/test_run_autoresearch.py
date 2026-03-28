"""Tests for autoresearch CLI helpers."""

from engine.autoresearch.run_autoresearch import _parse_max_cost_usd


def test_parse_max_cost_usd_unlimited_aliases():
    for value in ("none", "unlimited", "inf", "infinite", " NONE "):
        assert _parse_max_cost_usd(value) is None


def test_parse_max_cost_usd_numeric_value():
    assert _parse_max_cost_usd("50") == 50.0
    assert _parse_max_cost_usd("10000") == 10000.0

from pathlib import Path

import httpx

from engine.notifications.stdout import send_stdout
from engine.notifications.telegram import send_telegram
from engine.notifications.webhook import send_webhook
from engine.validation.ci_generator import generate_ci_yaml
from engine.validation.dry_run import dry_run_flow
from engine.validation.smoke_test import smoke_test_flow
from engine.validation.static_analysis import analyze_flow


FLOW = {
    'flow': {
        'id': 'val-test',
        'version': '1.0',
        'steps': [
            {'id': 'start', 'name': 'Start', 'type': 'noop'},
            {'id': 'finish', 'name': 'Finish', 'type': 'noop', 'terminal': True},
        ],
    }
}


def test_static_analysis():
    result = analyze_flow(FLOW)
    assert result['valid'] is True
    assert result['cycles'] == []
    assert result['unreachable_steps'] == []


def test_dry_run():
    result = dry_run_flow(FLOW, {'x': 1})
    assert result['ok'] is True
    assert result['visited_steps'] == ['start', 'finish']


def test_smoke_test():
    result = smoke_test_flow(FLOW, {'x': 1})
    assert result['status'] == 'completed'


def test_stdout_notification():
    text = send_stdout('hello', level='info')
    assert 'stdout' in text and 'hello' in text


def test_webhook_and_telegram_notifications():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={'ok': True}))
    with httpx.Client(transport=transport) as client:
        assert send_webhook('https://example.com/hook', {'x': 1}, client=client) == 200
        assert send_telegram('token', 'chat', 'hello', client=client) == 200


def test_ci_generator(tmp_path):
    out = tmp_path / 'ci.yml'
    text = generate_ci_yaml(out)
    assert 'functional-test' in text
    assert '3.13' in text
    assert out.exists()

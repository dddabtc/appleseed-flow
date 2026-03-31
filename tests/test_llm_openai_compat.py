import requests

from engine.llm_openai_compat import create_openai_compat_adapter


class DummyResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"status={self.status_code}")

    def json(self):
        return self._payload


def test_openai_compat_falls_back_on_primary_failure(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append(url)
        if "right.codes" in url:
            raise requests.RequestException("primary down")
        return DummyResponse(
            {
                "choices": [{"message": {"content": "fallback ok"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        )

    monkeypatch.setattr(requests, "post", fake_post)
    adapter = create_openai_compat_adapter(
        model="gpt-5.4",
        api_base="https://www.right.codes/codex/v1",
        api_key="rk",
        fallback_api_base="https://apiport.cc.cd/v1",
        fallback_api_key="ak",
    )

    assert adapter("hello") == "fallback ok"
    assert len(calls) == 2
    assert "right.codes" in calls[0]
    assert "apiport.cc.cd" in calls[1]
    assert adapter.snapshot_usage()["calls"] == 1


def test_openai_compat_chat_with_tools_falls_back(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append(url)
        if "right.codes" in url:
            raise requests.RequestException("primary down")
        return DummyResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "tc1",
                                    "type": "function",
                                    "function": {"name": "demo_tool", "arguments": "{}"},
                                }
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
            }
        )

    monkeypatch.setattr(requests, "post", fake_post)
    adapter = create_openai_compat_adapter(
        model="gpt-5.4",
        api_base="https://www.right.codes/codex/v1",
        api_key="rk",
        fallback_api_base="https://apiport.cc.cd/v1",
        fallback_api_key="ak",
    )

    result = adapter.chat_with_tools(
        messages=[{"role": "user", "content": "use tool"}],
        tools=[{"type": "function", "function": {"name": "demo_tool", "parameters": {}}}],
    )

    assert len(calls) == 2
    assert result["tool_calls"][0]["function"]["name"] == "demo_tool"
    assert adapter.snapshot_usage()["calls"] == 1


def test_openai_compat_raises_if_all_endpoints_fail(monkeypatch):
    def fake_post(url, json, headers, timeout):
        raise requests.RequestException("all down")

    monkeypatch.setattr(requests, "post", fake_post)
    adapter = create_openai_compat_adapter(
        model="gpt-5.4",
        api_base="https://www.right.codes/codex/v1",
        api_key="rk",
        fallback_api_base="https://apiport.cc.cd/v1",
        fallback_api_key="ak",
    )

    try:
        adapter("hello")
        assert False, "expected exception"
    except requests.RequestException as exc:
        assert "all down" in str(exc)

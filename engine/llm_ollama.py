"""Direct Ollama LLM adapter — no litellm dependency."""

import json
import logging
import requests

# Suppress litellm logging in case it's imported elsewhere
logging.getLogger("litellm").setLevel(logging.CRITICAL)
logging.getLogger("LiteLLM").setLevel(logging.CRITICAL)


def create_ollama_adapter(model: str, api_base: str, think: bool = False):
    """Create an adapter function that calls Ollama directly."""
    url = f"{api_base.rstrip('/')}/v1/chat/completions"

    def adapter(prompt: str) -> str:
        payload = {
            "model": model.replace("ollama/", ""),
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        if not think:
            payload["think"] = False
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    return adapter


def wire_ollama(
    model: str = "qwen3.5:9b",
    api_base: str = "http://127.0.0.1:11434",
    think: bool = False,
):
    """Wire Ollama as the global LLM adapter."""
    from engine.steps.llm_call import set_llm_adapter

    adapter = create_ollama_adapter(model=model, api_base=api_base, think=think)
    set_llm_adapter(adapter)
    return adapter

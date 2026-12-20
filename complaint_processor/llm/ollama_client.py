"""Local Ollama provider (no API key, no cost; runs open models on your own machine).

Uses Ollama's REST API (POST /api/chat) through the standard library, so no extra package is needed.
Start Ollama and pull a model first, e.g.:  ollama pull llama3.2
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from .base import LLMClient


class OllamaClient(LLMClient):
    name = "ollama"

    def __init__(self, host: str, model: str, timeout_seconds: float = 180.0, **kwargs):
        super().__init__(**kwargs)
        self._url = host.rstrip("/") + "/api/chat"
        self._model = model
        self._timeout = timeout_seconds

    def _complete(self, *, task: str, system: str, user: str, json_mode: bool) -> str:
        payload = {
            "model": self._model,
            "stream": False,
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            payload["format"] = "json"
        request = urllib.request.Request(
            self._url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:  # connection refused, DNS, HTTP errors
            raise RuntimeError(f"cannot reach Ollama at {self._url} ({exc}). Is 'ollama serve' running?") from exc
        content = (body.get("message") or {}).get("content")
        if not content:
            raise RuntimeError(f"Ollama returned no message content: {str(body)[:200]}")
        return content

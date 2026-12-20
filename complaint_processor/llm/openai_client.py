"""OpenAI provider (chat completions with JSON mode)."""

from __future__ import annotations

from .base import LLMClient


class OpenAIClient(LLMClient):
    name = "openai"

    def __init__(self, api_key: str, model: str, **kwargs):
        super().__init__(**kwargs)
        from openai import OpenAI  # imported lazily so the package is optional

        self._client = OpenAI(api_key=api_key)
        self._model = model

    def _complete(self, *, task: str, system: str, user: str, json_mode: bool) -> str:
        params = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            params["response_format"] = {"type": "json_object"}
        response = self._client.chat.completions.create(**params)
        return response.choices[0].message.content or ""
